"""Synthetic worker lifecycle. No physical transport or local credentials."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from ce_connection_v3.aoa import session
from ce_connection_v3.aoa.usb import DeviceSelector
from ce_connection_v3.protocol.wire import encode, NetworkError


class StopMonitor(unittest.TestCase):
    def setUp(self):
        self.s = s = session.AoaSession(session.SessionOptions(
            Path('unused'), Path('unused'), DeviceSelector(1,2,1,(1,))))
        s._channel_id = s._server_id = identity = '00000000-0000-4000-8000-000000000003'
        s._context = object()
        s._pairing_deadline = float('inf')
        self.bulk = self.enterContext(patch.object(session,'BulkTransport')).return_value
        self.bulk.protocol_version = 2
        self.bulk.read.return_value = b'x'
        self.hid = self.enterContext(patch.object(session,'HidDevices')).return_value
        self.hid.disable.return_value = None
        self.sock = self.enterContext(patch.object(session,'BioTLS')).return_value
        self.auth = encode(1,0,dict(versions=['3.0-AOA-M1'], codecs=['h264_annexb'], audio=False,
            control_capabilities=[], channel_id=identity, app_instance_id=identity, app_version='PRIVATE'))
        self.auth += encode(3,1,dict(app_instance_id=identity,token=s._tokens.issue().token))

    def finish(self, kind=None, **fields):
        def incoming(size):
            if not self.s._peer:
                return self.auth
            if not kind:
                return b''
            if kind == 5:
                self.s._state = 'streaming'
            return encode(kind,2,dict(session_id=self.s._peer.session_id, **fields))
        self.sock.recv.side_effect = incoming
        self.s._run()
        events = self.s.drain_events()
        self.errors = [e.metadata for e in events if e.kind=='error']
        stopped, = [e.metadata for e in events if e.kind=='stopped']
        self.assertNotIn('PRIVATE', str(stopped))
        return stopped

    def test_deferred_release(self):
        import threading
        resume, released = threading.Event(), threading.Event()
        reader = threading.Thread(target=resume.wait, args=(3,))
        reader.start()
        self.sock.reader.thread = reader
        self.sock.close.side_effect = NetworkError('close_timeout')
        self.bulk.close.side_effect = released.set
        try:
            stopped = self.finish()
            self.assertFalse(stopped['resources_released'])
            self.bulk.close.assert_not_called()
        finally:
            resume.set()
        self.assertTrue(released.wait(1))
        self.assertFalse(reader.is_alive())
        self.bulk.close.assert_called_once()

    def test_peer_eof(self):
        d = self.finish()
        self.assertEqual((d['stop_source'],d['failure_point'],d['reason']),('peer_eof','peer_eof','network'))

    def test_drain_before_tls(self):
        self.s._expected = object()
        self.bulk.read.side_effect = [b'x'*(4841+22),TimeoutError(),TimeoutError(),b'new handshake']
        with patch.object(session,'time',wraps=session.time) as clock:
            ticks = iter(i*.11 for i in range(200))
            clock.monotonic.side_effect = lambda:next(ticks)
            d = self.finish()
        self.assertEqual((d['drain_bytes'],d['drain_quiet']),(4863,1))
        self.sock.incoming.write.assert_called_once_with(b'new handshake')

    def test_continuous_data_rejects_reconnect(self):
        self.s._expected = object()
        self.bulk.read.return_value = b'x'*16384
        d = self.finish()
        self.assertEqual((d['first_error'],d['operation']),('usb_replug_required','reconnect_drain'))
        self.assertEqual((d['drain_bytes'],d['drain_quiet']),(262144,0))
        self.sock.do_handshake.assert_not_called()

    def test_drain_time_cap(self):
        self.s._expected = object()
        with patch.object(session,'time',wraps=session.time) as clock:
            ticks = iter(i*.06 for i in range(200))
            clock.monotonic.side_effect = lambda:next(ticks)
            d = self.finish()
        self.assertEqual(d['first_error'],'usb_replug_required')
        self.assertLess(d['drain_bytes'],100)
        self.assertEqual(d['drain_quiet'],0)
        self.sock.do_handshake.assert_not_called()

    def test_cancel_during_drain(self):
        self.s._expected = object()
        self.s._state = 'draining'
        def cancel(timeout):
            self.s.request_stop()
            return b'x'
        self.bulk.read.side_effect = cancel
        d = self.finish()
        self.assertEqual((d['first_error'],d['drain_quiet']),('none',0))
        self.sock.do_handshake.assert_not_called()

    def test_stop_priority_and_late_control(self):
        def incoming(size):
            if not self.s._peer:
                return self.auth
            sid = self.s._peer.session_id
            if not self.s._stop_requested:
                self.s._idr_deadline = 1
                self.s.request_stop()
                return encode(16,2,dict(session_id=sid,enabled=True,reason='user'))
            return encode(13,3,dict(session_id=sid,reason='user',resources_released=True))
        self.sock.recv.side_effect = incoming
        self.s._run()
        stopped, = [e.metadata for e in self.s.drain_events() if e.kind=='stopped']
        self.assertEqual(stopped['first_error'],'none')
        self.assertTrue(stopped['peer_resources_released'])
        self.hid.enable.assert_not_called()
        self.assertEqual(self.sock.sendall.call_count,3)

    def test_close_waits_for_stop_before_cancelling_usb(self):
        self.s._state = 'streaming'
        self.s._peer = object()
        self.s._thread = Mock()
        self.s._thread.is_alive.side_effect = [True,False]
        waits = []
        def join(timeout):
            waits.append((self.s._stop_requested, self.s._quit.is_set(), timeout))
        self.s._thread.join.side_effect = join
        self.s.close(timeout=3)
        self.assertEqual(waits[0],(True,False,2))
        self.assertEqual(waits[1][:2],(True,True))
        self.assertLessEqual(waits[1][2],3)

    def test_remote_stop_reason_survives_failed_ack(self):
        self.sock.sendall.side_effect = [None,None,NetworkError('usb_disconnected')]
        d = self.finish(12,reason='locked')
        self.assertEqual((d['stop_source'],d['reason']),('remote_stop','locked'))
        self.assertEqual((d['first_error'],d['write_kind']),('usb_disconnected',13))

    def test_remote_stop_without_error_event(self):
        d = self.finish(12,reason='locked')
        self.assertEqual((d['stop_source'],d['reason'],d['first_error']),('remote_stop','locked','none'))
        self.assertEqual(self.errors, [])

    def test_remote_revoke_without_error_event(self):
        d = self.finish(5,state='stopping',reason='projection_revoked',control_capabilities=[],
                        accessibility_enabled=False,user_control_enabled=False,projection_granted=False)
        self.assertEqual((d['stop_source'],d['reason']),('remote_stop','projection_revoked'))
        self.assertEqual(self.errors, [])

    def test_remote_error(self):
        d = self.finish(14,code='codec',fatal=True)
        self.assertEqual((d['stop_source'],d['first_error']),('remote_error','codec'))

    def test_local_stop(self):
        self.s._quit.set()
        d = self.finish()
        self.assertEqual((d['stop_source'],d['reason']),('local_stop','user'))

    def test_pong_write_failure_survives_cleanup(self):
        self.sock.sendall.side_effect = [None,None,NetworkError('usb_timeout')]
        self.hid.disable.side_effect = RuntimeError('PRIVATE')
        self.bulk.close.side_effect = RuntimeError('PRIVATE')
        d = self.finish(10,ping_id=1)
        self.assertEqual((d['stop_source'],d['first_error'],d['operation']),
                         ('local_error','usb_timeout','protocol'))
        self.assertEqual((d['failure_point'],d['write_kind'],d['tx_pong']),('usb_write',11,0))
        self.assertFalse(d['resources_released'])
        self.assertEqual(self.sock.sendall.call_count,3)
        self.assertEqual(self.errors[0]['code'],d['first_error'])

    def test_idr_error_preserved_when_reporting_fails(self):
        def expired(remote):
            self.s._failure_point = 'idr_deadline'
            raise NetworkError('timeout')
        self.s._serve = expired
        self.sock.sendall.side_effect = NetworkError('usb_timeout')
        d = self.finish()
        self.assertEqual((d['first_error'],d['failure_point'],d['write_kind']),('timeout','idr_deadline',0))
        self.s.diagnostics_snapshot()['failure_point'] = 'PRIVATE'
        self.assertEqual(self.s.diagnostics_snapshot()['failure_point'],'idr_deadline')
