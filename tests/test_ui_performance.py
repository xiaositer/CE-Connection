"""Preset/START and bounded local-clock measurements; no listener or phone."""
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
import os
import time
import unittest
from types import SimpleNamespace as NS
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import av
from PySide6.QtWidgets import QApplication
from ce_connection.network import ListenOptions, VideoConfig, EncodedVideo, NetworkMetrics
from ce_connection.ui.network_view import NetworkView
from ce_connection.ui.decoder import Decoder
from ce_connection.ui.performance import StreamSettings, DecoderPerformance, RateWindow, NetworkRateWindow
from test_ui_network import MockSession


class RecordingSession(MockSession):
    def request_start(self, **kwargs):
        self.requested=kwargs
        self.state='awaiting_projection'


class PerformanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def wait(self, predicate):
        end=time.monotonic()+3
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            time.sleep(.005)
        self.fail('performance test timed out')
    def test_presets_reach_start_and_stay_frozen_after_connection(self):
        for index,expected in ((0,(1920,60,8_000_000)),(1,(1280,30,4_000_000))):
            view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=RecordingSession,
                                ensure_identity=lambda p:(p/'server.pem',p/'private.key',p/'server-id')))
            try:
                view.address.setText('127.0.0.1')
                view.stream_preset.setCurrentIndex(index)
                view.start_listening()
                self.wait(lambda:view.worker is None)
                self.assertFalse(view.stream_preset.isEnabled())
                view.stream_preset.setCurrentIndex(1-index) # programmatic mutation cannot affect snapshot
                view.session.state='paired'
                view.request_capture()
                self.wait(lambda:view.worker is None)
                request=view.session.requested
                self.assertEqual((request['max_size'],request['max_fps'],request['bit_rate']),expected)
            finally:
                view.shutdown()
                self.wait(lambda:view.close_ready)
    def test_settings_boundaries_reject_bool_and_out_of_range(self):
        for settings in (StreamSettings(True,60,8000000),StreamSettings(1921,60,8000000),
                         StreamSettings(1920,61,8000000),StreamSettings(1920,60,0)):
            with self.assertRaises(ValueError):settings.validate()
        self.assertEqual(StreamSettings(1920,60,8000000).validate().max_size,1920)
    def test_local_rates_distinguish_decode_and_presentation(self):
        first=DecoderPerformance(1_000_000_000,1,1,0,0,0,0,0,0,0)
        later=replace(first,at_ns=2_000_000_000,consumed_au=60,codec_frames=60,
            converted_frames=60,decode_calls=60,decode_ns=60_000_000,convert_ns=120_000_000)
        window=RateWindow()
        self.assertIsNone(window.sample(first,0))
        self.assertEqual(window.sample(later,30),(60.0,30.0,1.0,2.0,0.0))
        self.assertIsNone(window.sample(replace(later,generation=2,at_ns=3_000_000_000),30))
        self.assertIsNone(window.sample(replace(later,generation=2,at_ns=3_000_000_000),30))
        self.assertIsNone(window.sample(replace(later,generation=2,at_ns=4_000_000_000,codec_frames=0),0))
        with self.assertRaises(FrozenInstanceError):later.codec_frames=9
    def test_periodic_ui_summary_is_not_per_frame_logging(self):
        view=NetworkView()
        class FakeDecoder:
            def performance_snapshot(self):return self.snapshot
        fake=FakeDecoder()
        fake.snapshot=DecoderPerformance(1_000_000_000,0,1,0,0,0,0,0,0,0)
        view.decoder=fake
        try:
            view.actual_size=(860,1920)
            view.update_performance()
            before=view.logs.toPlainText()
            fake.snapshot=replace(fake.snapshot,at_ns=2_000_000_000,codec_frames=60,converted_frames=60,decode_calls=60)
            view.presented_calls=45
            view.metrics_due=0
            view.update_performance()
            self.assertIn('860×1920',view.performance_label.text())
            self.assertIn('解码 60.0',view.performance_label.text())
            self.assertIn('呈现调用 45.0',view.performance_label.text())
            self.assertIn('接收 —',view.performance_label.text())
            self.assertEqual(view.logs.toPlainText(),before)
        finally:
            view.decoder=None
            view.shutdown()
            self.wait(lambda:view.close_ready)
    def test_real_network_metrics_contract_and_ui_rates(self):
        initial=NetworkMetrics(sampled_at_ns=1_000_000_000,epoch=1,generation=1,
            frames_received=0,frames_accepted=0,video_bytes_received=0,
            backpressure_events=0,idr_requests=0,idr_received=0,
            queued_au=0,queued_bytes=0,waiting_idr=0)
        later=replace(initial,sampled_at_ns=2_000_000_000,frames_received=60,
            frames_accepted=55,video_bytes_received=1_000_000,backpressure_events=1,idr_requests=2)
        window=NetworkRateWindow()
        self.assertIsNone(window.sample(initial))
        self.assertEqual(window.sample(later),(60.0,55.0,8.0,1,2))
        self.assertIsNone(window.sample(replace(later,epoch=2,sampled_at_ns=3_000_000_000)))
        self.assertIsNone(window.sample(replace(initial,epoch=2,sampled_at_ns=4_000_000_000)))
        view=NetworkView()
        fake=NS(snapshot=DecoderPerformance(1_000_000_000,0,1,0,0,0,0,0,0,0))
        fake.performance_snapshot=lambda:fake.snapshot
        session=NS(snapshot=initial)
        session.metrics_snapshot=lambda:session.snapshot
        view.decoder,view.session=fake,session
        try:
            view.update_performance()
            fake.snapshot=replace(fake.snapshot,at_ns=2_000_000_000,codec_frames=59)
            session.snapshot=later
            view.metrics_due=0
            view.update_performance()
            self.assertIn('接收 60.0',view.performance_label.text())
            self.assertIn('解码 59.0',view.performance_label.text())
            self.assertIn('接纳 55.0',view.stage_label.text())
            self.assertIn('8.00 Mbps',view.stage_label.text())
            self.assertEqual(view.logs.toPlainText(),'')
        finally:
            view.decoder=view.session=None
            view.shutdown()
            self.wait(lambda:view.close_ready)

    def test_1920_real_h264_snapshot_and_merged_notice(self):
        encoder=av.CodecContext.create('libx264','w')
        encoder.width,encoder.height=860,1920
        encoder.pix_fmt='yuv420p';encoder.time_base=Fraction(1,60)
        encoder.options={'preset':'ultrafast','tune':'zerolatency','bf':'0'}
        packets=[]
        for number in range(4):
            frame=av.VideoFrame(860,1920,'yuv420p')
            for index,plane in enumerate(frame.planes):
                plane.update(bytes([60+number if index==0 else 128])*plane.buffer_size)
            frame.pts=number
            packets.extend(encoder.encode(frame))
        packets.extend(encoder.encode(None))
        config=VideoConfig(1,860,1920,860,1920,0,(0,0,860,1920),b'')
        source=[EncodedVideo(1,index*16667,bool(packet.is_keyframe),bytes(packet),config) for index,packet in enumerate(packets)]
        notices=[]
        decoder=Decoder(source=lambda:source.pop(0) if source else None,notify=lambda:notices.append(1))
        try:
            self.wait(lambda:decoder.performance_snapshot().converted_frames==4)
            snapshot=decoder.performance_snapshot()
            self.assertEqual((snapshot.codec_frames,snapshot.converted_frames),(4,4))
            self.assertGreater(snapshot.decode_ns,0);self.assertGreater(snapshot.convert_ns,0)
            self.assertEqual(len(notices),1)
            image,error=decoder.take()
            self.assertIsNone(error)
            self.assertEqual((image[1].width(),image[1].height()),(860,1920))
        finally:self.assertTrue(decoder.close())
