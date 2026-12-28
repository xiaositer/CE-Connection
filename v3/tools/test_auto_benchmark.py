"""No ADB invocation. Synthetic telemetry and clock only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import auto_benchmark as b


def sample(t):
    row=dict.fromkeys(b.COUNTERS,t//1000)
    row.update(dict.fromkeys(b.PROFILE,1080))
    row.update(kind='sample',authenticated=1,quality_build=2107,t_ms=t,run_ms=t,
               request_max_size=1920,request_fps=60,request_bps=8000000,
               frames_received=t*60//1000,presented=t*55//1000,video_bytes_received=1000*t,
               phone_age_ms=500,last_complete_age_ms=10,private='PRIVATE')
    return row


class Checks(unittest.TestCase):
    def setUp(self):
        temp=self.enterContext(tempfile.TemporaryDirectory())
        self.path=Path(temp)/'aoa.jsonl'
        self.path.write_bytes(b'OLD\n')
        self.t=1000
        self.enterContext(patch.object(b,'clock',lambda:self.t))
        self.stream=b.Stream(self.path,8,60)

    def push(self,**values):
        self.t+=1000
        with self.path.open('a') as out:
            print(json.dumps(dict(sample(self.t),**values)),file=out)
        return self.stream.poll()[0]

    def test_rotation_report(self):
        self.assertEqual(self.stream.poll(),[])
        a=self.push()
        self.path.rename(self.path.with_suffix('.jsonl.1'))
        c=self.push()
        self.assertTrue(self.stream.ready)
        report=b.summarize([a,c],'still',1,0)
        self.assertEqual((report['receive_fps'],report['present_fps'],report['receive_mbps']),(60,55,8))
        self.assertNotIn('PRIVATE',str(report))

    def test_profile(self):
        with self.assertRaisesRegex(b.Stop,'profile'):self.push(request_bps=20000000)

    def test_session(self):
        self.push()
        with self.assertRaisesRegex(b.Stop,'session'):self.push(run_ms=1)

    def test_stall(self):
        self.t+=3500
        with self.assertRaisesRegex(b.Stop,'log_stalled'):self.stream.poll()

    def test_heartbeat(self):
        with self.assertRaisesRegex(b.Stop,'heartbeat_stalled'):
            for _ in range(7):self.push(rx_pong=0,phone_seq=0)

    def test_stopped(self):
        with self.assertRaisesRegex(b.Stop,'session_event'):self.push(kind='stopped')

    def test_unique(self):
        for serial in ('adb-ABC-xyz._adb-tls-connect._tcp','192.168.0.1:5555','emulator-5554'):
            with patch.object(b,'adb',return_value='List of devices attached\n'+serial+' device'):
                with self.assertRaises(b.Stop):b.unique()
        for state in ('unauthorized','offline','device\nb device'):
            with patch.object(b,'adb',return_value='List of devices attached\na '+state):
                with self.assertRaises(b.Stop):b.unique()

    def test_guard(self):
        with patch.object(b,'adb') as fake:
            fake.side_effect=lambda *args: ('List of devices attached\na device' if args[0]=='devices'
                else 'Physical size: 1440x3216' if args[-1]=='wm size' else 'OK')
            device=b.Device()
            for component in (b.CHART,b.PHONE,b.MESSAGES):
                device.guard(component,1)
                args=fake.call_args.args
                self.assertEqual(args[:3],('-s','a','shell'))
                self.assertIn('mCurrentFocus',args[-1])
                self.assertIn('topResumedActivity',args[-1])
                self.assertIn('input -d 0 swipe 720',args[-1])
            with self.assertRaises(b.Stop):device.guard('unknown',1)
            fake.side_effect=lambda *args:'List of devices attached\na device' if args[0]=='devices' else ''
            with self.assertRaisesRegex(b.Stop,'focus'):device.guard()

    def test_full_phase(self):
        self.push()
        self.push()
        def advance(seconds):
            self.t+=round(seconds*1000)
            if self.t%1000==0:
                with self.path.open('a') as out:print(json.dumps(sample(self.t)),file=out)
        calls=[]
        class Device:
            def guard(self,component,direction=0):calls.append(direction)
        with patch.object(b.time,'sleep',advance):
            result=b.phase(self.stream,Device(),'scroll',1,12)
        self.assertEqual(result['swipes'],8)
        self.assertEqual([d for d in calls if d],[1,-1]*4)
