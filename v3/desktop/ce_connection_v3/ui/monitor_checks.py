import json
from pathlib import Path
import tempfile
import unittest
from .monitor import Monitor, safe_fields


class MonitorTests(unittest.TestCase):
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
