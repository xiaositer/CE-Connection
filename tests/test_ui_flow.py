"""Real H.264 + production bounded queue; no listener, phone or main window."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import struct
import threading
import time
from types import SimpleNamespace
import unittest

import av
from ce_connection.network import NetworkSession, ListenOptions, VideoConfig, EncodedVideo
from ce_connection.ui.decoder import Decoder


def stream(count):
    encoder=av.CodecContext.create('libx264','w')
    encoder.width,encoder.height=128,72
    encoder.pix_fmt='yuv420p'
    encoder.time_base=Fraction(1,60)
    encoder.options={'preset':'ultrafast','tune':'zerolatency','g':'120','bf':'0'}
    packets=[]
    for number in range(count):
        frame=av.VideoFrame(128,72,'yuv420p')
        for index,plane in enumerate(frame.planes):
            plane.update(bytes([60+number if index==0 else 128])*plane.buffer_size)
        frame.pts=number
        packets.extend(encoder.encode(frame))
    packets.extend(encoder.encode(None))
    return [(bool(p.is_keyframe),bytes(p)) for p in packets]


def receiver():
    session=NetworkSession(ListenOptions('127.0.0.1',Path('unused'),Path('unused'),27184))
    session._granted=True
    session._config=VideoConfig(1,128,72,128,72,0,(0,0,128,72),b'')
    session._generation=1
    session._waiting_idr=False
    session._pts=-1
    session._peer=SimpleNamespace(session_id='fixed-test-id')
    requests=[]
    session._send=lambda *args:requests.append(args)
    return session,requests


class ContinuousFlowTests(unittest.TestCase):
    def wait(self, condition):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if condition():return
            time.sleep(.005)
        self.fail('background flow timeout')

    def test_gui_stall_before_after_30_60fps_bursts(self):
        for fps in (30,60):
            with self.subTest(fps=fps):
                packets=stream(12)
                # Baseline: emulate the old GUI's 50ms/3-AU dequeue, then a
                # GUI stall lasting the remaining 11 frame intervals. Only the
                # initially supplied AU can decode while that GUI sleeps.
                old,requests=receiver()
                legacy_decoder=Decoder()
                try:
                    for number,(idr,data) in enumerate(packets):
                        old._video_frame(struct.pack('!QB',number*1000000//fps,int(idr))+data,1)
                        if number==0:
                            # The old tick drains up to 3, then the GUI stalls.
                            for _ in range(3):
                                video=old.take_video()
                                if video is None: break
                                legacy_decoder.push(video)
                            self.wait(lambda:legacy_decoder.stats()[1]==1)
                        time.sleep(1/fps)
                    self.assertEqual(legacy_decoder.stats()[1],1)
                    self.assertIsNone(legacy_decoder.take()[1])
                finally:
                    self.assertTrue(legacy_decoder.close())
                self.assertTrue(old._waiting_idr)
                self.assertTrue(requests)
                self.assertTrue(old._idr_deadline is not None or getattr(old,'_pending_keyframe_reason',None) is not None)
                self.assertIsNone(old.take_video())
                # Same production queue, same compressed sample, and 3-AU
                # short bursts. No Qt events or GUI consumption at all.
                new,new_requests=receiver()
                notifications=[]
                decoder=Decoder(source=new.take_video,notify=lambda:notifications.append(1))
                try:
                    for offset in range(0,len(packets),3):
                        for number in range(offset,min(offset+3,len(packets))):
                            idr,data=packets[number]
                            new._video_frame(struct.pack('!QB',number*1000000//fps,int(idr))+data,1)
                        time.sleep(3/fps)
                    self.wait(lambda:decoder.stats()[1]==len(packets))
                    self.assertFalse(new._waiting_idr)
                    self.assertEqual(new_requests,[])
                    self.assertEqual(decoder.stats()[:2],(12,12))
                    self.assertEqual(len(decoder.queue),0)
                    self.assertLessEqual(len(notifications),1)
                    image,error=decoder.take()
                    self.assertIsNone(error)
                    self.assertIsNotNone(image)
                finally:
                    self.assertTrue(decoder.close())

    def test_source_mode_rejects_push_and_suspends_before_close(self):
        calls=[]
        def source():
            calls.append(1)
            return None
        decoder=Decoder(source=source)
        try:
            self.wait(lambda:len(calls)>0)
            with self.assertRaises(RuntimeError):
                decoder.push(None)
            decoder.suspend()
            time.sleep(.02)  # allow a pre-suspend source call to complete
            count=len(calls)
            time.sleep(.03)
            self.assertEqual(len(calls),count)
            self.assertEqual(len(decoder.queue),0)
        finally:
            self.assertTrue(decoder.close())

    def test_slow_decoder_remains_bounded_and_recovers_only_at_idr(self):
        # Block the real source/decoder worker after it takes its first AU;
        # this models a slow decode stage without an extra encoded FIFO.
        session,requests=receiver()
        packets=stream(8)
        entered,release=threading.Event(),threading.Event()
        calls=[]
        def slow_source():
            item=session.take_video()
            if item is not None and not calls:
                calls.append(1)
                entered.set()
                release.wait(1)
            return item
        decoder=Decoder(source=slow_source)
        try:
            idr,data=packets[0]
            session._video_frame(struct.pack('!QB',0,int(idr))+data,1)
            self.assertTrue(entered.wait(1))
            for number,(idr,data) in enumerate(packets[1:],1):
                session._video_frame(struct.pack('!QB',number*16666,int(idr))+data,1)
            self.assertTrue(session._waiting_idr)
            self.assertTrue(requests)
            self.assertLessEqual(len(session._videos),3)
            self.assertEqual(len(decoder.queue),0)
            release.set()
            self.wait(lambda:decoder.stats()[1]==1)
            # After the dependency tail was dropped, deliver a real new IDR.
            idr,data=stream(1)[0]
            session._video_frame(struct.pack('!QB',999999,int(idr))+data,1)
            self.wait(lambda:decoder.stats()[1]==2)
            self.assertFalse(session._waiting_idr)
            self.assertIsNone(decoder.take()[1])
        finally:
            release.set()
            self.assertTrue(decoder.close())
