"""Synthetic only. No phone, screen grab, real monitor directory or USB access."""
from fractions import Fraction
import json
from pathlib import Path
import tempfile
import unittest

from .monitor import Monitor, safe_fields
from .performance import StreamSettings
from .quality import BUILD, SCENES, Quality, geometry


class QualityChecks(unittest.TestCase):
    def test_scaling_and_clip(self):
        for dpr in (1,1.25,1.5,2):
            d=geometry((800,600),(300,600),(600,1200),dpr)
            self.assertEqual(d['draw_w'],300*dpr)
            self.assertEqual(d['physical_w'],800*dpr)
            self.assertEqual(d['scale_y_milli'],500*dpr)
        clipped=geometry((200,300),(300,600),(600,1200),1.5)
        self.assertEqual((clipped['draw_w'],clipped['draw_h'],clipped['scale_y_milli']),(300,450,750))

    def test_percentiles_boundary_reset_and_scene(self):
        q=Quality(StreamSettings(1920,60,8000000),0)
        now=10_000_000
        q.present(now,None)
        for i in range(1,101):
            now+=i*1_000_000
            q.present(now,now-2_000_000)
        row=q.snapshot(now,reset=True)
        self.assertEqual((row['gap_p95_ms'],row['gap_p99_ms'],row['stalls']),(95,99,0))
        self.assertEqual(row['process_count'],100)
        q.present(now+100_000_001,None)
        row=q.snapshot(now+100_000_001)
        self.assertEqual((row['gap_count'],row['gap_p95_ms'],row['run_stalls']),(1,101,1))
        q.begin_scene(now+200_000_000,2)
        q.present(now+10_000_000_000,None)
        q.present(now+13_000_000_000,None)
        row=q.snapshot(now+13_000_000_000)
        self.assertEqual((row['scene_gap_count'],row['scene_gap_p99_ms'],row['scene_gap_max_us']),(1,2001,3000000))
        self.assertEqual((row['run_gap_count'],row['run_stalls'],row['scene_stalls']),(102,2,1))
        self.assertNotIn('process_p95_ms',row)
        self.assertEqual(row['run_process_p95_ms'],2)

    def test_summary_rotation_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/'quality.jsonl'
            archive.write_bytes(b'x'*262144)
            m=Monitor(set(),root)
            for kind in ('segment','stopped'):
                m.record(kind,dict(quality_build=BUILD,scene=3,run_gap_p95_ms=21,screen='SECRET',received_ns=42))
            m.close()
            self.assertFalse(m.failed)
            self.assertTrue((root/'quality.jsonl.1').exists())
            rows=[json.loads(line) for line in archive.read_text().splitlines()]
            self.assertEqual([r['kind'] for r in rows],['segment','stopped'])
            for row in rows:
                self.assertEqual(set(row),{'quality_build','kind','scene','run_gap_p95_ms','t_ms'})
        self.assertEqual(safe_fields(dict(quality_build=1,scene=len(SCENES),draw_w=True,process_count=-1)),{})

    def test_summary_write_failure_does_not_stop_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'quality.jsonl').mkdir()
            m=Monitor(set(),root)
            m.record('stopped',dict(quality_build=BUILD))
            m.record('sample',dict(draw_h=123))
            m.close()
            self.assertTrue(m.failed)
            self.assertEqual(json.loads(m.path.read_text().splitlines()[-1])['draw_h'],123)

    def test_event_driven_decoder_owns_crop(self):
        import av
        import threading
        from types import SimpleNamespace as NS
        from .decoder import Decoder
        enc=av.CodecContext.create('libx264','w')
        enc.width=enc.height=64
        enc.pix_fmt='yuv420p'
        enc.time_base=Fraction(1,30)
        enc.options={'tune':'zerolatency'}
        src=av.VideoFrame(64,64,'yuv420p')
        for plane in src.planes:plane.update(bytes([128])*plane.buffer_size)
        packet=enc.encode(src)[0]
        queue=[]
        ready,output=threading.Event(),threading.Event()
        decoder=Decoder(source=lambda:queue.pop() if queue else None,notify=output.set,source_ready=ready)
        try:
            queue.append(NS(generation=1,is_idr=True,presentation_time_us=1,data=bytes(packet),
                            config=NS(width=64,height=64,csd=b'',content_rect=(2,2,59,55))))
            ready.set()
            self.assertTrue(output.wait(2))
            image,error=decoder.take()
            self.assertIsNone(error)
        finally:
            self.assertTrue(decoder.close())
        self.assertEqual((image[1].width(),image[1].height()),(59,55))
        self.assertGreater(image[1].pixelColor(58,54).red(),100)

    def test_real_pyav_reordered_video_preserves_pixels_and_packet_tag(self):
        import av
        enc=av.CodecContext.create('libx264','w')
        enc.width=enc.height=64
        enc.pix_fmt='yuv420p'
        enc.time_base=Fraction(1,30)
        enc.options={'x264-params':'bframes=2:b-adapt=0:scenecut=0'}
        packets=[]
        for i in range(12):
            frame=av.VideoFrame(64,64,'yuv420p')
            for j,plane in enumerate(frame.planes):
                plane.update(bytes([i*16+16 if not j else 128])*plane.buffer_size)
            frame.pts=i
            packets.extend(enc.encode(frame))
        packets.extend(enc.encode(None))
        self.assertNotEqual([p.pts for p in packets],list(range(12)))
        def decode(tagged):
            dec=av.CodecContext.create('h264','r')
            dec.thread_count=1
            frames=[]
            for i,p in enumerate(packets):
                packet=av.Packet(bytes(p))
                if tagged:packet.pts=10**15+i
                frames.extend(dec.decode(packet))
            self.assertLess(len(frames),12)
            frames.extend(dec.decode(None))
            return frames
        reference=decode(False)
        tagged=decode(True)
        def pixels(frames):
            for frame in frames:
                for plane in frame.planes:
                    data=bytes(plane)
                    for y in range(plane.height):
                        offset=y*plane.line_size
                        yield data[offset:offset+plane.width]
        self.assertEqual(list(pixels(reference)),list(pixels(tagged)))
        self.assertEqual([f.pts for f in tagged],[10**15+i for i,p in sorted(enumerate(packets),key=lambda x:x[1].pts)])
