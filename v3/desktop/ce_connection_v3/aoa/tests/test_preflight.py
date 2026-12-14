"""Offline preflight regressions: no libusb loading, device, keys or listeners."""
from pathlib import Path
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ce_connection_v3.aoa.session import AoaSession, SessionOptions
from ce_connection_v3.aoa.usb import BulkTransport, DeviceSelector, enumerate_devices, descriptor_eligibility
from ce_connection_v3.protocol.pairing import build_pairing_payload, parse_pairing_payload
from ce_connection_v3.protocol.wire import NetworkError


class PreflightTests(unittest.TestCase):
    def test_hub_cannot_reach_any_vendor_request(self):
        with patch('ce_connection_v3.aoa.usb._library',return_value=(Mock(),Mock())):
            transport=BulkTransport(DeviceSelector(0x05e3,0x0626,2,(2,)),threading.Event())
        transport._find=Mock(return_value=SimpleNamespace(bDeviceClass=9))
        transport._ctrl=Mock()
        with self.assertRaisesRegex(NetworkError,'^usb_hub$'):
            transport.open('00000000-0000-4000-8000-000000000003')
        transport._ctrl.assert_not_called()

    def test_enumeration_describes_eligibility_without_vendor_probe(self):
        hub=SimpleNamespace(idVendor=0x05e3,idProduct=0x0626,bus=2,port_numbers=(2,),bDeviceClass=9)
        phone=SimpleNamespace(idVendor=0x1234,idProduct=1,bus=1,port_numbers=(1,),bDeviceClass=0)
        core=Mock();core.find.return_value=[hub,phone]
        with patch('ce_connection_v3.aoa.usb._library',return_value=(core,Mock())), patch('ce_connection_v3.aoa.metadata._snapshot',return_value=()):
            entries=enumerate_devices()
        self.assertEqual(len(entries),1)  # Hub omitted from selectable inventory.
        self.assertEqual(entries[0].vid,0x1234)
        self.assertTrue(entries[0].eligible)  # Not a OnePlus/OEM allowlist.
        self.assertEqual(entries[0].eligibility_reason,'protocol_probe_required')
        self.assertEqual(descriptor_eligibility(9),(False,'usb_hub'))
        self.assertEqual(descriptor_eligibility(None),(False,'usb_descriptor'))

    def test_start_failure_keeps_preflight_code_and_starts_no_usb_worker(self):
        session=AoaSession(SessionOptions(Path('not-read.pem'),Path('not-read.key'),DeviceSelector(1,2,1,(1,))))
        with patch('ce_connection_v3.aoa.session.prepare_context',side_effect=NetworkError('identity_certificate')):
            with patch('ce_connection_v3.aoa.session.threading.Thread') as worker:
                with self.assertRaisesRegex(NetworkError,'^identity_certificate$'):
                    session.start()
                worker.assert_not_called()

    def test_dummy_context_can_return_qr_before_any_worker_runs(self):
        session=AoaSession(SessionOptions(Path('not-read.pem'),Path('not-read.key'),DeviceSelector(1,2,1,(1,))))
        with patch('ce_connection_v3.aoa.session.prepare_context',return_value=(object(),'a'*64,'00000000-0000-4000-8000-000000000003')):
            with patch('ce_connection_v3.aoa.session.threading.Thread') as worker:
                info=session.start()
                worker.return_value.start.assert_called_once()
                worker.call_args.kwargs['target']  # Callable recorded; never invoked.
        payload=build_pairing_payload(info,expires_at_unix_ms=1796947200000)
        parsed=parse_pairing_payload(payload)
        self.assertEqual(parsed.channel_id,info.channel_id)
        self.assertNotIn(info.token,repr(info))

    def test_unknown_usb_failure_is_not_reported_as_tls(self):
        session=AoaSession(SessionOptions(Path('not-read.pem'),Path('not-read.key'),DeviceSelector(1,2,1,(1,))))
        session._channel_id='00000000-0000-4000-8000-000000000003'
        with patch('ce_connection_v3.aoa.session.BulkTransport') as bulk:
            bulk.return_value.open.side_effect=RuntimeError('private-exception-text')
            session._run()
        error=next(e for e in session.drain_events() if e.kind=='error')
        self.assertEqual(error.metadata['code'],'usb_internal')
        self.assertEqual(error.metadata['operation'],'usb_open')
        self.assertNotIn('private-exception-text',repr(error))


if __name__=='__main__':
    unittest.main()
