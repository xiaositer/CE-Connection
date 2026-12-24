import json
from pathlib import Path
import tempfile
import unittest
from .monitor import Monitor, safe_fields


class MonitorTests(unittest.TestCase):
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
