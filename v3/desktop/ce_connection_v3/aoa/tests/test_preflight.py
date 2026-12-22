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
    @patch('ce_connection_v3.aoa.session.threading.Thread')
    @patch('ce_connection_v3.aoa.session.prepare_context')
    def test_reconnect_checks_certificate_and_renews_token(self, prepare, thread):
        from ce_connection_v3.aoa.session import Reconnect
        from ce_connection_v3.aoa.usb import AccessoryIdentity
        selector = DeviceSelector(0x18d1,0x2d00,1,(1,))
        ticket = Reconnect(AccessoryIdentity(selector,3,b'digest',2),'channel','a'*64)
        options = SessionOptions(Path('unused'),Path('unused'),selector,ticket)
        prepare.return_value = (object(),'b'*64,'id')
        with self.assertRaisesRegex(NetworkError,'usb_replug_required'):
            AoaSession(options).start()
        thread.assert_not_called()
        prepare.return_value = (object(),'a'*64,'id')
        with self.assertRaisesRegex(NetworkError,'usb_replug_required'):
            AoaSession(options).start()
        ticket = Reconnect(ticket.identity, ticket.channel, ticket.fingerprint)
        options = SessionOptions(Path('unused'),Path('unused'),selector,ticket)
        session = AoaSession(options)
        stale = session._tokens.issue().token
        self.assertIsNone(session.start())
        self.assertFalse(session._tokens.consume(stale))
        with self.assertRaisesRegex(NetworkError,'busy'):
            session.renew_pairing()
        session._set_state('awaiting_app')
        first = session.renew_pairing()
        with self.assertRaisesRegex(NetworkError,'usb_replug_required'):
            AoaSession(options).start()
        thread.assert_called_once()
        self.assertEqual(first.channel_id, ticket.channel)
        second = session.renew_pairing()
        self.assertNotEqual(first.token, second.token)
        self.assertFalse(session._tokens.consume(first.token))
        self.assertTrue(session._tokens.consume(second.token))
        self.assertFalse(session._tokens.consume(second.token))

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

class FakeUsbError(Exception):
    def __init__(self, code):
        self.backend_error_code = code
        self.errno = None


class SwitchTests(unittest.TestCase):
    def setUp(self):
        self.core = Mock(USBError=FakeUsbError, USBTimeoutError=TimeoutError)
        self.util = Mock()
        with patch('ce_connection_v3.aoa.usb._library',return_value=(self.core,self.util)):
            self.transport = BulkTransport(DeviceSelector(1,2,1,(3,)),threading.Event())
        self.oem = Mock(idVendor=1,idProduct=2,bus=1,port_numbers=(3,),bDeviceClass=0)
        self.aoa = Mock(idVendor=0x18d1,idProduct=0x2d01,bus=1,port_numbers=(3,),bDeviceClass=0)
        self.core.find.side_effect = [[self.oem],[self.aoa]]
        self.failure = -4
        def control(direction,request,value,index,data,timeout):
            if request == 51:
                return bytes([2,0])
            if request == 52:
                return len(data)
            self.assertEqual(request,53)
            if self.failure:
                raise FakeUsbError(self.failure)
            return 0
        self.oem.ctrl_transfer.side_effect = control
        class Interface(list):
            bInterfaceClass,bInterfaceSubClass,bInterfaceProtocol = 255,255,0
        endpoints = Interface(SimpleNamespace(bEndpointAddress=a,bmAttributes=2) for a in (129,2))
        self.aoa.get_active_configuration.return_value = {(0,0):endpoints}
        self.aoa.ctrl_transfer.return_value = bytes([0])
        self.reader = self.enterContext(patch('ce_connection_v3.aoa.metadata._collect',return_value=()))
        for key,val in (('_running',False),('_status','ready'),('_due',float('inf')),('_rows',()),('_ready',threading.Event())):
            self.enterContext(patch('ce_connection_v3.aoa.metadata.'+key,val))

    def test_disconnect_on_start_then_verified_same_port(self):
        self.transport.open('fixture')
        self.assertEqual([c.args[1] for c in self.oem.ctrl_transfer.call_args_list],[51]+[52]*6+[53])
        self.util.claim_interface.assert_called_once_with(self.aoa,0)
        self.assertEqual((self.transport.ep_in,self.transport.ep_out),(129,2))

    def test_reconnect_no_vendor_requests(self):
        self.aoa.serial_number, self.aoa.address = 'PRIVATE', 7
        self.transport.open('fixture')
        expected = self.transport.accessory_identity
        self.assertNotIn('PRIVATE', repr(expected))
        self.transport.close()
        self.transport.selector = expected.selector
        self.core.find.side_effect = None
        self.core.find.return_value = [self.aoa]
        self.aoa.ctrl_transfer.reset_mock()
        for serial, address, channel, identity in [
                ('PRIVATE',7,'fixture',None), ('OTHER',7,'fixture',expected),
                ('PRIVATE',8,'fixture',expected), ('PRIVATE',7,'other',expected),
                (None,7,'fixture',expected)]:
            self.aoa.serial_number, self.aoa.address = serial, address
            with self.assertRaisesRegex(NetworkError, 'usb_replug_required'):
                self.transport.open(channel, expected=identity)
            self.aoa.ctrl_transfer.assert_not_called()
        self.aoa.serial_number = 'PRIVATE'
        self.transport.open('fixture', expected=expected)
        self.assertEqual(self.transport.protocol_version, 2)
        self.assertEqual([call.args[1] for call in self.aoa.ctrl_transfer.call_args_list], [10])

    def test_other_control_error_is_not_disconnect_or_switch(self):
        self.failure = -9
        with self.assertRaisesRegex(NetworkError,'^usb_control$'):
            self.transport.open('fixture')
        self.assertEqual(self.core.find.call_count,1)

    def test_no_device_on_probe_is_terminal(self):
        self.oem.ctrl_transfer.side_effect = FakeUsbError(-4)
        with self.assertRaisesRegex(NetworkError,'^usb_disconnected$'):
            self.transport.open('fixture')
        self.assertEqual(self.core.find.call_count,1)

    def test_wrong_bus_cannot_replace_device(self):
        self.aoa.bus = 2
        with patch('ce_connection_v3.aoa.usb.time.monotonic',side_effect=[0,1,11]), patch.object(self.transport.cancel,'wait'):
            with self.assertRaisesRegex(NetworkError,'^usb_disconnected$'):
                self.transport.open('fixture')
        self.util.claim_interface.assert_not_called()

    def test_fresh_missing_mi00_overrides_warm_empty_cache(self):
        self.failure = None
        root = r'USB\VID_18D1&PID_2D01\Fake'
        self.reader.return_value = [
            dict(instance=root,paths=['PCIROOT(0)#USBROOT(0)#USB(3)']),
            dict(instance=r'USB\VID_18D1&PID_2D01&MI_00\Fake',parent=root,problem=28,inf='',service=''),
            dict(instance=r'USB\VID_18D1&PID_2D01&MI_01\Fake',parent=root,problem=0,inf='adb.inf',service='WinUSB')]
        with patch('ce_connection_v3.aoa.metadata.os',name='os') as platform:
            platform.name = 'nt'
            with self.assertRaisesRegex(NetworkError,'^usb_driver_missing$'):
                self.transport.open('fixture')
        self.reader.assert_called_once()
        self.aoa.get_active_configuration.assert_not_called()

    def test_session_preserves_open_error_codes(self):
        for code in ('usb_control','usb_driver_missing'):
            session=AoaSession(SessionOptions(Path('unused.pem'),Path('unused.key'),DeviceSelector(1,2,1,(3,))))
            session._channel_id='00000000-0000-4000-8000-000000000003'
            with patch('ce_connection_v3.aoa.session.BulkTransport') as bulk:
                bulk.return_value.open.side_effect=NetworkError(code)
                session._run()
                bulk.return_value.open.assert_called_once()
            error=next(e for e in session.drain_events() if e.kind=='error')
            self.assertEqual((error.metadata['code'],error.metadata['operation']),(code,'usb_open'))
