import json
from pathlib import Path
import tempfile
import unittest
from .monitor import Monitor, safe_fields


class MonitorTests(unittest.TestCase):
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
