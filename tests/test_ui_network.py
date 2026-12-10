"""Network UI/decoder development regression; no phone or listener required."""
from dataclasses import replace
from fractions import Fraction
import os
import time
import unittest
from types import SimpleNamespace as NS
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import av
from PySide6.QtWidgets import QApplication
from ce_connection.network import ListenOptions, PairingInfo, NetworkEvent, VideoConfig, EncodedVideo
from ce_connection.ui.decoder import Decoder
from ce_connection.ui.network_view import NetworkView, safe_event_diagnostics


class MockSession:
    state = 'listening'
    def __init__(self, options):
        self.events = []
        self.closed = False
        self.videos = []
    def start_listening(self):
        return PairingInfo(address='127.0.0.1',port=27184,certificate_sha256='a'*64,token='B'*26,expires_in_seconds=120)
    renew_pairing = start_listening
    def request_start(self, **kwargs):
        self.state = 'awaiting_projection'
    def close(self, timeout):
        self.closed = True
    def drain_events(self):
        events,self.events=self.events,[]
        return events
    def take_video(self):
        return self.videos.pop(0) if self.videos else None


class NetworkUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def wait(self, condition):
        end=time.monotonic()+3
        while time.monotonic()<end:
            self.app.processEvents()
            if condition(): return
            time.sleep(.01)
        self.fail('timeout')
    def test_mock_pairing_and_stop(self):
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda: view.worker is None)
        self.assertIn('a'*64,view.pairing.toPlainText())
        session=view.session
        session.events=[NetworkEvent('paired',None,{})]
        view.tick()
        self.assertEqual(view.pairing.toPlainText(),'')
        session.events=[NetworkEvent('stopped',None,{})]
        view.tick()
        self.assertIsNone(view.generation)
        self.assertTrue(view.display.pixmap().isNull())
        view.shutdown()
        self.wait(lambda:view.close_ready)
        self.assertTrue(session.closed)
    def test_invalid_address_no_session(self):
        view=NetworkView()
        view.address.setText('0.0.0.0')
        view.start_listening()
        self.assertIsNone(view.session)
        view.shutdown()
        self.wait(lambda:view.close_ready)
    def test_error_code_survives_stopped_and_status_without_secret(self):
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda:view.worker is None)
        view.session.events=[NetworkEvent('error',None,{'code':'bad_frame','token':'fake-private-value'}),
                             NetworkEvent('stopped',None,{'reason':'network'}),
                             NetworkEvent('status',None,{'state':'listening'})]
        view.tick()
        self.assertEqual(view.last_failure,'bad_frame')
        self.assertIn('bad_frame',view.status.text())
        self.assertIn('bad_frame',view.display.text())
        self.assertNotIn('fake-private-value',view.logs.toPlainText())
        view.session.events=[NetworkEvent('error',None,{'code':'fake-raw-secret'})]
        view.tick()
        self.assertNotIn('fake-raw-secret',view.logs.toPlainText())
        self.assertEqual(view.last_failure,'unknown_error')
        view.shutdown()
        self.wait(lambda:view.close_ready)
        self.assertIn('unknown_error',view.status.text())

    def test_false_projection_is_not_mislabeled_as_revocation(self):
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda:view.worker is None)
        view.session.events=[NetworkEvent('status',None,{'state':'awaiting_projection','projection_granted':False,'reason':'none'})]
        view.tick()
        self.assertIsNone(view.last_failure)
        self.assertIn('projection_not_granted',view.logs.toPlainText())
        view.session.events=[NetworkEvent('status',None,{'state':'stopped','projection_granted':False,'reason':'projection_revoked'})]
        view.tick()
        self.assertEqual(view.last_failure,'projection_revoked')
        view.shutdown()
        self.wait(lambda:view.close_ready)

    def test_backend_timeout_metadata_survives_terminal_events(self):
        from types import MappingProxyType
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda:view.worker is None)
        details=MappingProxyType(dict(code='timeout',origin='peer',phase='streaming',
            failure_point='remote_error',last_message_type=14,configs=1,frames_received=1,
            frames_accepted=1,pending_bytes=24,buffered_bytes=0,rx_ping=1,rx_pong=0,
            tx_ping=2,tx_pong=1,last_complete_age_ms=6001,
            token='fixed-secret-not-for-output',payload=b'private-bytes'))
        view.session.events=[NetworkEvent('error',None,details),
            NetworkEvent('stopped',None,dict(phase='streaming',failure_point='remote_error',
                last_message_type=14,configs=1,frames_received=1,frames_accepted=1,reason='error')),
            NetworkEvent('status',None,{'state':'listening'})]
        view.tick()
        log=view.logs.toPlainText()
        for field in ('origin=peer','phase=streaming','failure_point=remote_error',
                      'last_message_type=14','configs=1','frames_received=1','frames_accepted=1',
                      'pending_bytes=24','buffered_bytes=0','rx_ping=1','rx_pong=0',
                      'tx_ping=2','tx_pong=1','last_complete_age_ms=6001','reason=error'):
            self.assertIn(field,log)
        self.assertNotIn('fixed-secret-not-for-output',log)
        self.assertNotIn('private-bytes',log)
        self.assertIn('timeout',view.status.text())
        view.shutdown()
        self.wait(lambda:view.close_ready)

    def test_backend_diagnostics_reject_non_schema_values(self):
        class NeverStringify:
            def __str__(self): raise AssertionError('Must not stringify arbitrary object')
            def __repr__(self): raise AssertionError('Must not repr arbitrary object')
        metadata=dict(origin=NeverStringify(),phase='fake-secret-'+('x'*100),
            failure_point='not-allowed',last_message_type=True,configs=-1,
            frames_received=1.5,frames_accepted=2**64,token=NeverStringify(),
            payload=NeverStringify())
        output=safe_event_diagnostics(metadata)
        self.assertEqual(output,'origin=unknown phase=unknown failure_point=unknown last_message_type=unknown configs=unknown frames_received=unknown frames_accepted=unknown')
        self.assertEqual(safe_event_diagnostics(NeverStringify()),'')
        self.assertEqual(safe_event_diagnostics({'configs':0,'frames_received':2**64-1}),
                         'configs=0 frames_received=18446744073709551615')
        for point in ('auth_deadline','read_deadline','idr_deadline','inbound_idle','pts_regression'):
            self.assertEqual(safe_event_diagnostics({'failure_point':point}),f'failure_point={point}')
        self.assertEqual(safe_event_diagnostics({'origin':'local_validation','last_message_type':8}),
                         'origin=local_validation last_message_type=8')

    def test_packet_heartbeat_diagnostic_boundaries(self):
        counters=('rx_ping','rx_pong','tx_ping','tx_pong','last_complete_age_ms')
        for key in counters:
            self.assertEqual(safe_event_diagnostics({key:0}),f'{key}=0')
            self.assertEqual(safe_event_diagnostics({key:2**64-1}),f'{key}=18446744073709551615')
            for value in (True,False,1.5,-1,2**64,'fake-secret'):
                self.assertEqual(safe_event_diagnostics({key:value}),f'{key}=unknown')
        for key in ('pending_bytes','buffered_bytes'):
            for value in (0,24,16384,4194304):
                self.assertEqual(safe_event_diagnostics({key:value}),f'{key}={value}')
            for value in (-1,True,4194305,'secret',b'private-frame-bytes'):
                self.assertEqual(safe_event_diagnostics({key:value}),f'{key}=unknown')
        for reason in ('user','projection_revoked','locked','network','error'):
            self.assertEqual(safe_event_diagnostics({'reason':reason}),f'reason={reason}')
        self.assertEqual(safe_event_diagnostics({'reason':'fake-secret'}),'reason=unknown')
        self.assertEqual(safe_event_diagnostics({'pending_bytes':24}),'pending_bytes=24')
        self.assertNotIn('origin=',safe_event_diagnostics({'pending_bytes':24}))

    def test_invalid_idr_has_specific_decoder_error(self):
        decoder=Decoder()
        config=VideoConfig(1,128,72,128,72,0,(0,0,128,72),b'')
        decoder.push(EncodedVideo(1,0,True,b'not an Annex B IDR',config))
        errors=[]
        def ready():
            image,error=decoder.take()
            if error: errors.append(error)
            return bool(errors)
        self.wait(ready)
        self.assertEqual(errors,['idr_missing'])
        self.assertTrue(decoder.close())

    def test_single_frame_ready_before_delayed_config_and_initial_status(self):
        from test_ui_flow import stream
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda:view.worker is None)
        config=VideoConfig(1,128,72,128,72,0,(0,0,128,72),b'')
        data=stream(1)[0][1]
        view.session.videos=[EncodedVideo(1,0,True,data,config)]
        # Decoder completes the only frame without any GUI/config processing.
        deadline=time.monotonic()+2
        while view.decoder.stats()[1] != 1 and time.monotonic()<deadline:
            time.sleep(.005)
        self.assertEqual(view.decoder.stats()[1],1)
        view.on_frame_ready(view.decode_token)
        self.assertTrue(view.display.pixmap().isNull())
        self.assertIsNotNone(view.decoder.image)
        # Intentionally put stale initial permission-wait after config.
        view.session.state='streaming'
        view.session.events=[NetworkEvent('video_config',None,{'config':config}),
            NetworkEvent('status',None,{'state':'awaiting_projection','projection_granted':False,'reason':'none'})]
        view.tick()
        self.assertFalse(view.display.pixmap().isNull())
        self.assertEqual(view.decoder.stats()[1],1)
        self.assertEqual(view.session.videos,[])
        # False permission is not ignored if the backend is no longer streaming.
        view.session.state='paired'
        view.session.events=[NetworkEvent('status',None,{'state':'awaiting_projection','projection_granted':False,'reason':'none'})]
        view.tick()
        self.assertTrue(view.display.pixmap().isNull())
        self.assertFalse(view.accepting_video)
        old_token=view.decode_token
        view.stop_receiving()
        self.wait(lambda:view.session is None)
        view.start_listening()
        self.wait(lambda:view.worker is None)
        # Old queued ready must not consume/ack a new decoder notification.
        with view.decoder.lock:
            view.decoder.notification_pending=True
        view.on_frame_ready(old_token)
        self.assertTrue(view.decoder.notification_pending)
        self.assertTrue(view.display.pixmap().isNull())
        view.shutdown()
        self.wait(lambda:view.close_ready)

    def test_repeated_bounded_decoder_stop(self):
        for _ in range(3):
            decoder = Decoder()
            start = time.monotonic()
            self.assertTrue(decoder.close())
            self.assertLess(time.monotonic() - start, .7)
            self.assertFalse(decoder.thread.is_alive())
    def test_real_h264_decode_reset_and_stop(self):
        encoder=av.CodecContext.create('libx264','w')
        encoder.width,encoder.height=128,72
        encoder.pix_fmt='yuv420p'
        encoder.time_base=Fraction(1,30)
        encoder.options={'preset':'ultrafast','tune':'zerolatency'}
        frame=av.VideoFrame(128,72,'yuv420p')
        for index, plane in enumerate(frame.planes):
            plane.update(bytes([80 if index==0 else 128])*plane.buffer_size)
        packets=encoder.encode(frame)+encoder.encode(None)
        config=VideoConfig(1,128,72,128,72,0,(0,0,128,72),b'')
        decoder=Decoder()
        decoder.push(EncodedVideo(1,0,True,b''.join(bytes(p) for p in packets),config))
        result=[]
        def ready():
            picture,error=decoder.take()
            self.assertIsNone(error)
            if picture: result.append(picture)
            return bool(result)
        self.wait(ready)
        self.assertEqual(result[0][1].width(),128)
        decoder.reset()
        self.assertEqual(decoder.take(),(None,None))
        config2=replace(config,generation=2)
        decoder.push(EncodedVideo(2,0,False,b'not decoded without IDR',config2))
        time.sleep(.1)
        self.assertEqual(decoder.take(),(None,None))
        result.clear()
        decoder.push(EncodedVideo(2,0,True,b"".join(bytes(p) for p in packets),config2))
        self.wait(ready)
        self.assertEqual(result[0][0],2)
        start=time.monotonic()
        self.assertTrue(decoder.close())
        self.assertLess(time.monotonic()-start,.7)
        # Same compressed sample through GUI's actual event/video adapter.
        view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=MockSession,ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
        view.address.setText('127.0.0.1')
        view.start_listening()
        self.wait(lambda:view.worker is None)
        view.session.state='streaming'
        view.session.events=[NetworkEvent('video_config',None,{'config':config}),
                             NetworkEvent('status',None,{'state':'streaming'})]
        view.session.videos=[EncodedVideo(1,0,True,b''.join(bytes(p) for p in packets),config)]
        self.wait(lambda:not view.display.pixmap().isNull())
        self.assertEqual(view.generation,1)
        view.session.events=[NetworkEvent('status',None,{'state':'stopped','projection_granted':False})]
        view.tick()
        self.assertTrue(view.display.pixmap().isNull())
        self.assertIsNone(view.generation)
        view.shutdown()
        self.wait(lambda:view.close_ready)
