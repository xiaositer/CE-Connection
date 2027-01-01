import json
from pathlib import Path
import tempfile
import unittest
from .monitor import Monitor, safe_fields
from .quality import BUILD


class MonitorTests(unittest.TestCase):
    def test_stage_windows(self):
        from .decoder import StageTiming
        for name in ('decode','convert','ui_wait','present'):
            stage = StageTiming(name)
            stage.add(1500600)
            stage.add(700600)
            first = stage.snapshot()
            self.assertEqual(first, stage.snapshot(reset=True))
            self.assertEqual(safe_fields(first), first)
            prefix = 'stage_'+name+'_'
            self.assertEqual(first[prefix+'win_sum_us'], 2201)
            self.assertEqual(first[prefix+'win_max_us'], 1500)
            self.assertEqual(stage.snapshot()[prefix+'win_n'], 0)
            stage.add(100000)
            tail = stage.snapshot()
            self.assertEqual(tail[prefix+'n'], 3)
            self.assertEqual(tail[prefix+'max_us'], 1500)
            self.assertEqual(tail[prefix+'win_max_us'], 100)

    def test_wheel_snapshots(self):
        from .video_display import WHEEL_FIELDS
        self.assertEqual(len(WHEEL_FIELDS), 14)
        initial = dict.fromkeys(WHEEL_FIELDS, 0)
        final = {key:i+1 for i,key in enumerate(WHEEL_FIELDS)}
        with tempfile.TemporaryDirectory() as tmp:
            monitor = Monitor(set(), Path(tmp))
            monitor.record('sample', initial)
            monitor.record('stopped', final)
            monitor.close()
            rows = [json.loads(line) for line in monitor.path.read_text().splitlines()]
            for row, expected in zip(rows, (initial, final), strict=True):
                self.assertEqual({k:row[k] for k in WHEEL_FIELDS}, expected)
        for value in (True, -1, '1'):
            self.assertEqual(safe_fields(dict.fromkeys(WHEEL_FIELDS,value)), {})

    @staticmethod
    def chart_sample(second):
        from .chart_report import PROFILE,COUNTERS
        elapsed=second//2*2000
        step=0 if elapsed<6000 else 1+(elapsed-6000)//12000
        row=dict.fromkeys(PROFILE,1)
        row.update(dict.fromkeys(COUNTERS,second))
        row.update(kind='sample',quality_build=BUILD,authenticated=1,t_ms=second*1000,run_ms=second*1000,
                   phone_seq=second//2+1,rx_pong=second//2,phone_age_ms=second%2*1000,
                   chart_v=1,chart_id=1,chart_step=step,chart_ms=elapsed,private='SECRET')
        return row

    def test_touch_summary_fields(self):
        fields=dict(touch_v=1,hid_error_bp=[1,10000,0,-1,230],touch_sent=10,touch_wait_count=10,
                    touch_wait_total_us=129,touch_wait_max_us=70,touch_failed=0)
        self.assertEqual(safe_fields(dict(**fields,x=123,y=456)),fields)
        self.assertEqual(safe_fields(dict(touch_v=True,hid_error_bp=[1]*5)),{})
        for bad in ([10001]*5,[-2]*5,[False]*5,[1]*6):
            self.assertEqual(safe_fields(dict(touch_v=1,hid_error_bp=bad)),dict(touch_v=1))

    def test_diagnostic_privacy(self):
        from ..aoa.touch_diagnostics import PHONE_LIMITS,TOUCH_COUNTERS
        diag=dict.fromkeys(PHONE_LIMITS,0)
        diag.update(v=1,manual=1,max_bp=-1)
        fields=dict.fromkeys(TOUCH_COUNTERS,12)
        fields.update(touch_v=1,touch_diag_pair=1,touch_diag=diag)
        self.assertEqual(safe_fields(dict(**fields,x=2,control_id=123)),fields)
        for bad in (dict(x=7),dict(manual=True),dict(virtual=65536),dict(max_bp=-2),dict(v=2)):
            row=safe_fields(dict(touch_v=1,touch_diag=dict(diag,**bad)))
            self.assertEqual(row,dict(touch_v=1))

    def test_control_summary_fields(self):
        fields=dict(control_wait_count=5,control_wait_max_ms=18,control_wait_total_ms=25,
                    control_merged=12,control_depth_peak=2,keyboard_wait_count=3,keyboard_wait_max_ms=9,
                    hid_items=[0,8,14,15,15],hid_ms=[40,4000,150,150,150])
        self.assertEqual(safe_fields(dict(**fields,secret='ignored')),fields)
        self.assertEqual(safe_fields(dict(hid_items=[False]*5,hid_ms=[1]*4,keyboard_wait_count=True)),{})

    def test_chart_completion(self):
        from .chart_report import ChartReport
        chart=ChartReport()
        for t in range(55):
            result=chart.accept(self.chart_sample(t))
        self.assertEqual(result['status'],'complete')
        self.assertEqual([r['ms'] for r in result['phases']],[4000]+[10000]*4)
        self.assertNotIn('SECRET',str(result))
        self.assertIsNone(chart.accept(self.chart_sample(55)))

    def test_chart_interruptions(self):
        from .chart_report import ChartReport
        from ..aoa.phone_quality import chart_fields
        for change in (dict(run_ms=0),dict(chart_step=5,chart_ms=54000)):
            chart=ChartReport()
            for t in range(50):
                chart.accept(self.chart_sample(t))
            self.assertEqual(chart.accept(dict(self.chart_sample(50),**change))['status'],'incomplete')
        self.assertFalse(chart_fields(dict(v=True,id=1,step=0,ms=1)))
        self.assertFalse(chart_fields(dict(v=1,id=1,step=5,ms=1)))
        self.assertTrue(chart_fields(dict(v=1,id=1,step=5,ms=54000)))
        self.assertFalse(chart_fields(dict(v=1,id=1,step=5,ms=55000)))
        self.assertFalse(chart_fields(dict(v=2,id=1,step=11,ms=125999)))
        self.assertTrue(chart_fields(dict(v=2,id=1,step=12,ms=65000)))
        for change in (dict(kind='stopped'),dict(chart_step=3),dict(chart_step=6),
                       dict(chart_id=2),dict(phone_age_ms=6000),dict(t_ms=5000)):
            chart=ChartReport()
            chart.accept(self.chart_sample(0))
            result=chart.accept(dict(self.chart_sample(1),**change))
            self.assertIn(result['status'],('cancelled','incomplete'))

    def test_extended_chart(self):
        from .chart_report import ChartReport
        from ..aoa.phone_quality import chart_fields
        chart=ChartReport()
        for t in range(127):
            row=self.chart_sample(t)
            row.update(chart_fields(dict(v=2,id=1,step=row['chart_step'],ms=row['chart_ms'])))
            result=chart.accept(row)
        self.assertEqual((result['chart_v'],result['status']),(2,'complete'))
        self.assertEqual([p['stage'] for p in result['phases']],
                         ['warmup']+['still','scroll','fast','variable','extreme']*2)
        self.assertEqual([p['round'] for p in result['phases']],[0]+[1]*5+[2]*5)

    def test_chart_writer(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            monitor=Monitor((),Path(directory))
            with patch('time.monotonic_ns') as clock:
                for t in range(55):
                    clock.return_value=t*1_000_000_000
                    monitor.record('sample',dict(self.chart_sample(t),authenticated=True))
            monitor.close()
            text=(Path(directory)/'chart.jsonl').read_text(encoding='utf8')
            self.assertEqual(json.loads(text)['status'],'complete')
            self.assertNotIn('SECRET',text)

    def test_sync_extension(self):
        from ..aoa.phone_quality import LIMITS,SYNC,parse_phone_quality
        row=dict(dict.fromkeys(LIMITS,0),v=1,seq=1)
        pressure=dict(v=1,frames=1,bytes=0,age=0,stale=0)
        sync=dict(dict.fromkeys(SYNC,0),v=1,local=1,early=1,wait_n=2,response_n=1,
                  response_max_us=123,response_sum_us=123)
        snapshot=parse_phone_quality(row,None,pressure,sync)
        self.assertEqual(safe_fields(snapshot)['phone_sync_response_max_us'],123)
        for invalid in ({'early':True},{'v':2},{'private':'SECRET'},{'retry':3},
                        {'local':0},{'recover_sum_us':1},{'wait_n':3},
                        {'response_max_us':2000000,'response_sum_us':2000000}):
            self.assertIsNone(parse_phone_quality(row,None,pressure,dict(sync,**invalid)))
        self.assertIsNone(parse_phone_quality(dict(row,seq=2),snapshot,pressure,dict(sync,early=0)))
        self.assertIsNotNone(parse_phone_quality(dict(row,seq=2),snapshot,pressure,sync))

    def test_phone_quality_limits_and_privacy(self):
        from ..aoa.phone_quality import LIMITS,parse_phone_quality
        row=dict.fromkeys(LIMITS,0)
        row.update(v=1,seq=1)
        valid=parse_phone_quality(row)
        self.assertEqual(safe_fields(valid),valid)
        self.assertIsNone(parse_phone_quality(row,previous=valid))
        self.assertIsNone(parse_phone_quality(dict(row,pts_p95_ms=10,pts_p99_ms=10)))
        prior=dict(row,outputs=1,peak_au=2,wait_n=1,send_n=1,send_sum_us=2000,
                   send_max_us=2000,send_p95_ms=2,send_p99_ms=2)
        snapshot=parse_phone_quality(prior)
        for invalid in ({'outputs':0,'wait_n':0,'send_n':0,'send_sum_us':0,'send_max_us':0,
                         'send_p95_ms':0,'send_p99_ms':0},{'peak_au':1},{'send_sum_us':1000,
                         'send_max_us':1000,'send_p95_ms':1,'send_p99_ms':1}):
            self.assertIsNone(parse_phone_quality(dict(prior,seq=2,**invalid),snapshot))
        later=dict(prior,seq=2,outputs=101,pts_n=100,output_n=100,wait_n=101,send_n=101,
                   send_p95_ms=1,send_p99_ms=1,send_sum_us=102000)
        self.assertIsNotNone(parse_phone_quality(later,snapshot))
        for invalid in ({'seq':True},{'v':2},{'peak_au':4},{'outputs':-1},{'send_n':1},
                        {'send_p95_ms':2002},{'serial':'PRIVATE'},{'peak_bytes':1<<24}):
            self.assertIsNone(parse_phone_quality(dict(row,**invalid)))
        pressure=dict(v=1,frames=2,bytes=1,age=1,stale=3)
        extended=dict(row,peak_au=5)
        prior=parse_phone_quality(extended,pressure=pressure)
        self.assertEqual(safe_fields(prior)['phone_bp_frames'],2)
        self.assertIsNone(parse_phone_quality(dict(extended,seq=2),prior,dict(pressure,frames=1)))
        for invalid in ({'v':True},{'age':0},{'stale':6},{'serial':'PRIVATE'}):
            self.assertIsNone(parse_phone_quality(extended,pressure=dict(pressure,**invalid)))
        self.assertEqual(safe_fields(dict(phone_seq='SECRET',phone_v=True,phone_peak_au=6,
                                          phone_age_ms=-1,phone_identity=123)),{})

    def test_reconnect_counts_without_payload(self):
        fields=dict(operation='reconnect_drain',drain_bytes=4863,drain_quiet=1,drain_ms=220)
        self.assertEqual(safe_fields(dict(fields,drain_payload='PRIVATE')),fields)

    def test_io_fields(self):
        metrics = dict(usb_read_status='busy', usb_read_busy_ms=10, usb_write_peak_us=123,
                       tls_in_bytes=300, ping_rtt_ms=2, idr_bytes=400, drop_wait_idr=1)
        self.assertEqual(safe_fields(dict(metrics, usb_write_status='SECRET',
                                         control_depth=True, control_wait_ms=-1)), metrics)

    def test_release_flags(self):
        flags = dict(resources_released=True, peer_resources_released=False)
        fields = safe_fields(flags)
        self.assertEqual(fields, dict(resources_released=1, peer_resources_released=0))
        self.assertTrue(all(type(value) is int for value in fields.values()))
        for invalid in (0, 1, 'True', None, []):
            self.assertEqual(safe_fields(dict.fromkeys(flags, invalid)), {})

    def test_whitelist(self):
        fields = safe_fields(dict(device='x',code='x',reason='x',rx_ping=True,
            queued_bytes=-1,first_error='token',phase=['auth'],write_kind=256,
            tx_ping=2**63,idr_requests=3,stop_source='local_error'))
        self.assertEqual(fields,{'idr_requests':3,'stop_source':'local_error'})

    def test_reconnect_diagnostic_fields_are_strict_whitelist(self):
        data = dict(accessory_verified=True, authenticated=False, reconnect_eligible=True,
                    reconnect_reason='none', stop_stage='awaiting_scan')
        self.assertEqual(safe_fields(data), dict(accessory_verified=1, authenticated=0,
            reconnect_eligible=1, reconnect_reason='none', stop_stage='awaiting_scan'))
        for key in ('accessory_verified','authenticated','reconnect_eligible'):
            for invalid in (0, 1, 'True', None, []):
                self.assertEqual(safe_fields({key:invalid}), {})
        for invalid in ('PRIVATE','eligible','',1,None):
            self.assertEqual(safe_fields(dict(reconnect_reason=invalid,
                stop_stage=invalid)), {})
        fields = safe_fields(dict(reconnect_reason='cleanup_failed',
            stop_stage='protocol', reconnect_payload='PRIVATE', channel_id='PRIVATE'))
        self.assertEqual(fields, dict(reconnect_reason='cleanup_failed',
            stop_stage='protocol'))

    def test_rotate(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=Monitor({'timeout'},Path(tmp),limit=100)
            for i in range(20):
                m.record('sample',dict(rx_ping=i,payload='SECRET'))
            m.record('stopped',dict(first_error='timeout',token='SECRET'))
            m.close()
            self.assertFalse(m.failed)
            self.assertEqual(len(list(Path(tmp).iterdir())),3)
            for p in Path(tmp).iterdir():
                self.assertNotIn('SECRET',p.read_text())
            self.assertEqual(json.loads(m.path.read_text().splitlines()[-1])['first_error'],'timeout')
