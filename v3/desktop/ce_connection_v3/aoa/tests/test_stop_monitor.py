"""Synthetic worker lifecycle. No physical transport or local credentials."""
from pathlib import Path
import socket
import unittest
from unittest.mock import Mock, patch

from ce_connection_v3.aoa import session
from ce_connection_v3.aoa.usb import AccessoryIdentity, DeviceSelector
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

    def test_phone_quality_optional_stop(self):
        from ce_connection_v3.aoa.phone_quality import LIMITS
        row=dict.fromkeys(LIMITS,0)
        row.update(v=1,seq=1,cfg_initial=1,cfg_frames=2,peak_au=3)
        d=self.finish(12,reason='user',phone_quality=row)
        self.assertEqual((d['phone_cfg_frames'],d['phone_peak_au'],d['phone_seq']),(2,3,1))
        self.assertGreaterEqual(d['phone_age_ms'],0)
        self.assertNotIn('phone_quality',d)

    def test_phone_quality_pong_binding(self):
        from ce_connection_v3.aoa.phone_quality import LIMITS
        import time
        row=dict.fromkeys(LIMITS,0)
        row.update(v=1,seq=1,outputs=1)
        def incoming(size):
            if not self.s._peer:return self.auth
            sid=self.s._peer.session_id
            self.s._ping_sent=(7,time.monotonic_ns())
            return (encode(11,2,dict(session_id=sid,ping_id=6,phone_quality=dict(row,seq=9)))+
                    encode(11,3,dict(session_id=sid,ping_id=7,phone_quality=row))+
                    encode(11,4,dict(session_id=sid,ping_id=7,phone_quality=dict(row,seq=2)))+
                    encode(12,5,dict(session_id=sid,reason='user',phone_quality=dict(row,seq=3,outputs=0))))
        self.sock.recv.side_effect=incoming
        self.s._run()
        stopped,=[e.metadata for e in self.s.drain_events() if e.kind=='stopped']
        self.assertEqual(stopped['phone_seq'],1)
        self.assertEqual(stopped['first_error'],'none')

    def test_malformed_extension_does_not_break_stop(self):
        d=self.finish(12,reason='user',phone_quality=dict(seq=True,unknown='PRIVATE'))
        self.assertNotIn('phone_seq',d)
        self.assertEqual(d['first_error'],'none')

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
        self.s._state = 'connecting'
        self.s.request_stop()
        d = self.finish()
        self.assertEqual((d['stop_source'],d['reason']),('local_stop','user'))
        self.assertFalse(d['reconnect_eligible'])
        self.assertIsNone(self.s.reconnect)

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

    def fresh_scan_session(self):
        s = session.AoaSession(session.SessionOptions(
            Path('unused'), Path('unused'), DeviceSelector(1,2,1,(1,))))
        s._channel_id = s._server_id = '00000000-0000-4000-8000-000000000003'
        s._context = object()
        s._fingerprint = 'c'*64
        s._pairing_deadline = float('inf')
        bulk = self.enterContext(patch.object(session,'BulkTransport')).return_value
        bulk.protocol_version = 2
        hid = self.enterContext(patch.object(session,'HidDevices')).return_value
        hid.disable.return_value = None
        sock = self.enterContext(patch.object(session,'BioTLS')).return_value
        return s, bulk, hid, sock

    def stopped_of(self, s):
        events = s.drain_events()
        errors = [e.metadata for e in events if e.kind=='error']
        stopped, = [e.metadata for e in events if e.kind=='stopped']
        return stopped, errors

    def cancel_waiting_scan(self, s, bulk):
        def cancel(timeout=None):
            s.request_stop()
            return b''
        bulk.read.side_effect = cancel
        s._run()
        return self.stopped_of(s)

    def test_first_scan_cancel_keeps_single_use_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        selector = DeviceSelector(1,2,1,(1,))
        identity = AccessoryIdentity(selector, 3, b'digest', 2)
        bulk.accessory_identity = identity
        stale = s._tokens.issue().token
        stopped, errors = self.cancel_waiting_scan(s, bulk)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reason'],stopped['stop_source']),
                         ('none','user','local_stop'))
        self.assertEqual((stopped['accessory_verified'],stopped['authenticated'],
                          stopped['reconnect_eligible'],stopped['reconnect_reason'],
                          stopped['stop_stage']),
                         (True,False,True,'none','awaiting_scan'))
        self.assertTrue(stopped['resources_released'])
        self.assertFalse(s._tokens.consume(stale))
        ticket = s.reconnect
        self.assertIsNotNone(ticket)
        self.assertEqual((ticket.identity,ticket.channel,ticket.fingerprint),
                         (identity,s._channel_id,'c'*64))
        self.assertTrue(ticket.claim())
        self.assertFalse(ticket.claim())
        self.assertNotIn('digest',repr(stopped))

    def test_repeat_reconnect_cancel_keeps_same_channel_once(self):
        selector = DeviceSelector(1,2,1,(1,))
        identity = AccessoryIdentity(selector, 3, b'digest', 2)
        fingerprint = 'd'*64
        channel = '00000000-0000-4000-8000-000000000004'
        ticket = session.Reconnect(identity, channel, fingerprint)
        s = session.AoaSession(session.SessionOptions(
            Path('unused'), Path('unused'), selector, ticket))
        s._context = object()
        bulk = self.enterContext(patch.object(session,'BulkTransport')).return_value
        bulk.protocol_version = 2
        bulk.accessory_identity = identity
        hid = self.enterContext(patch.object(session,'HidDevices')).return_value
        hid.disable.return_value = None
        self.enterContext(patch.object(session,'BioTLS'))
        class SyncThread:
            def __init__(self, target, **kwargs): self.target = target
            def start(self): self.target()
            def is_alive(self): return False
        s._drain_reconnect = Mock()
        def cancel(timeout=None):
            s.request_stop()
            return b''
        bulk.read.side_effect = cancel
        with patch.object(session,'prepare_context',return_value=(object(),fingerprint,'server')), \
             patch.object(session.threading,'Thread',SyncThread):
            self.assertIsNone(s.start())
        bulk.open.assert_called_once_with(channel, expected=identity)
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['reconnect_eligible'],stopped['reconnect_reason'],
                          stopped['stop_stage']),
                         (True,'none','awaiting_scan'))
        self.assertFalse(ticket.claim())
        issued = s.reconnect
        self.assertIsNotNone(issued)
        self.assertIsNot(issued, ticket)
        self.assertEqual((issued.identity,issued.channel,issued.fingerprint),
                         (identity,channel,fingerprint))
        self.assertTrue(issued.claim())
        self.assertFalse(issued.claim())

    def test_scan_cancel_without_identity_no_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        bulk.accessory_identity = None
        stopped, errors = self.cancel_waiting_scan(s, bulk)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['accessory_verified'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason']),
                         (False,False,'no_identity'))
        self.assertIsNone(s.reconnect)

    def test_scan_cancel_cleanup_failure_no_reconnect(self):
        s, bulk, hid, _ = self.fresh_scan_session()
        bulk.accessory_identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        hid.disable.return_value = ['PRIVATE']
        stopped, errors = self.cancel_waiting_scan(s, bulk)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['accessory_verified'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['resources_released']),
                         (True,False,'cleanup_failed',False))
        self.assertIsNone(s.reconnect)

    def test_scan_expiry_no_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        bulk.accessory_identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        s._pairing_deadline = 0
        bulk.read.return_value = b''
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual([e['code'] for e in errors], ['expired'])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason']),
                         ('expired',False,'error'))
        self.assertIsNone(s.reconnect)

    def test_cancel_after_tls_data_no_reconnect(self):
        s, bulk, _, sock = self.fresh_scan_session()
        bulk.accessory_identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.read.return_value = b'first-tls-bytes'
        def stop_handshake():
            s.request_stop()
            raise NetworkError('usb_cancelled')
        sock.do_handshake.side_effect = stop_handshake
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['stop_stage']),
                         ('none',False,'tls_received','tls_handshake'))
        self.assertIsNone(s.reconnect)
        sock.incoming.write.assert_called_once_with(b'first-tls-bytes')

    def test_cancel_during_drain_no_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        s._expected = identity
        s._state = 'draining'
        def cancel(timeout):
            s.request_stop()
            return b'x'
        bulk.read.side_effect = cancel
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['stop_stage']),
                         ('none',False,'not_scan_cancel','reconnect_drain'))
        self.assertIsNone(s.reconnect)

    def test_expired_deadline_then_close_during_read_no_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        def expire_and_close(timeout=None):
            s._pairing_deadline = 0
            s.close(timeout=0)
            raise socket.timeout()
        bulk.read.side_effect = expire_and_close
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['stop_stage']),
                         ('none',False,'not_scan_cancel','awaiting_scan'))
        self.assertIsNone(s.reconnect)

    def test_cancel_before_open_complete_no_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        s._state = 'connecting'
        def cancel_during_open(channel, expected=None):
            s.request_stop()
        bulk.open.side_effect = cancel_during_open
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['stop_stage']),
                         ('none',False,'not_scan_cancel','awaiting_scan'))
        self.assertIsNone(s.reconnect)

    def test_close_during_waiting_scan_keeps_reconnect(self):
        s, bulk, _, _ = self.fresh_scan_session()
        selector = DeviceSelector(1,2,1,(1,))
        identity = AccessoryIdentity(selector, 3, b'digest', 2)
        bulk.accessory_identity = identity
        def close_waiting(timeout=None):
            s.close(timeout=0)
            return b''
        bulk.read.side_effect = close_waiting
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['first_error'],stopped['reconnect_eligible'],
                          stopped['reconnect_reason'],stopped['stop_stage']),
                         ('none',True,'none','awaiting_scan'))
        ticket = s.reconnect
        self.assertIsNotNone(ticket)
        self.assertEqual((ticket.identity,ticket.channel,ticket.fingerprint),
                         (identity,s._channel_id,'c'*64))

    def test_repeated_cancel_keeps_first_latch(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        def cancel_twice(timeout=None):
            s.request_stop()
            s._pairing_deadline = 0
            s.request_stop()
            return b''
        bulk.read.side_effect = cancel_twice
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['reconnect_eligible'],stopped['reconnect_reason']),
                         (True,'none'))
        self.assertIsNotNone(s.reconnect)

    def test_repeated_cancel_does_not_override_first_non_scan_cancel(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        s._state = 'connecting'
        s.request_stop()
        s._state = 'awaiting_app'
        s._pairing_deadline = float('inf')
        s.request_stop()
        bulk.read.return_value = b''
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['reconnect_eligible'],stopped['reconnect_reason']),
                         (False,'not_scan_cancel'))
        self.assertIsNone(s.reconnect)

    def test_restart_resets_cancel_latch(self):
        s, bulk, _, _ = self.fresh_scan_session()
        identity = AccessoryIdentity(DeviceSelector(1,2,1,(1,)),3,b'digest',2)
        bulk.accessory_identity = identity
        s._state = 'connecting'
        def cancel_during_open(channel, expected=None):
            s.request_stop()
        bulk.open.side_effect = cancel_during_open
        s._run()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['reconnect_eligible'],stopped['reconnect_reason']),
                         (False,'not_scan_cancel'))
        self.assertIsNone(s.reconnect)
        bulk.open.side_effect = None
        def cancel_waiting(timeout=None):
            s.request_stop()
            return b''
        bulk.read.side_effect = cancel_waiting
        class SyncThread:
            def __init__(self, target, **kwargs): self.target = target
            def start(self): self.target()
            def is_alive(self): return False
        with patch.object(session,'prepare_context',return_value=(object(),'c'*64,'server')), \
             patch.object(session.threading,'Thread',SyncThread):
            s.start()
        stopped, errors = self.stopped_of(s)
        self.assertEqual(errors, [])
        self.assertEqual((stopped['reconnect_eligible'],stopped['reconnect_reason']),
                         (True,'none'))
        self.assertIsNotNone(s.reconnect)
