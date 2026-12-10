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
from ce_connection.ui.network_view import NetworkView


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
