"""Explicit offline regression entry. Fixed dummy secrets, no USB or GUI display."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import time
import threading
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch
import segno
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from ce_connection_v3 import protocol
from ce_connection_v3.aoa import DeviceInfo, DeviceSelector, PairingInfo, NetworkError, NetworkMetrics
from .window import AoaWindow
from .qr_image import qr_image

DUMMY=PairingInfo('00000000-0000-4000-8000-000000000003','a'*64,'A'*26,120)


class FakeSession:
    def __init__(self,options):
        self.options=options
        self.state='awaiting_app'
        self.renewals=0
    def start(self):return DUMMY
    def renew_pairing(self):
        self.renewals+=1
        return PairingInfo(DUMMY.channel_id,DUMMY.certificate_sha256,'B'*26,120)
    def take_video(self):return None
    def drain_events(self):return []
    def release_inputs(self):pass
    def close(self,timeout=3):self.state='stopped'
    def metrics_snapshot(self):return NetworkMetrics(time.monotonic_ns(),1,0,0,0,0,0,0,0,0,0,0)


class QrStateChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.api=NS(DeviceSelector=DeviceSelector,SessionOptions=lambda **kw:NS(**kw),
            AoaSession=FakeSession,enumerate_devices=lambda **kw:(
                DeviceInfo(0x05e3,0x0626,2,(2,),9,False,'usb_hub','USB Hub','unknown','unknown'),
                DeviceInfo(0x22d9,0x1234,1,(1,),0,True,'protocol_probe_required','NE2210','phone_candidate','pnp_topology'),
                DeviceInfo(1,2,3,(3,),0,True,'protocol_probe_required','Network adapter','unknown','unknown'),
                DeviceInfo(3,4,3,(4,),0,True,'protocol_probe_required','Bluetooth','unknown','unknown')))
        self.view=AoaWindow(self.api,protocol)
        self.view.timer.stop();self.view.keepalive.stop()
    def wait(self,predicate):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            self.view.tick();self.app.processEvents()
            if predicate():return
            time.sleep(.005)
        self.fail('offline UI worker timeout')
    def tearDown(self):
        self.view.closing=True;self.view.disconnect_session()
        self.wait(lambda:self.view.close_ready)
    def connect(self):
        self.view.refresh_devices()
        self.wait(lambda:self.view.worker is None)
        self.view.devices.setCurrentIndex(1)
        with patch('ce_connection_v3.protocol.certificates.ensure_identity',
                   return_value=(Path('fake-cert'),Path('fake-key'),Path('fake-id'))):
            self.view.connect_device()
            self.wait(lambda:self.view.worker is None)
        self.assertFalse(self.view.qr.pixmap().isNull())
    @patch('ce_connection_v3.aoa.driver_diagnostics.collect_driver_summary')
    def test_driver_snapshot(self, collect):
        view=self.view
        status=view.status.text()
        pairing=view.qr.text()
        collect.return_value=('<b>22d9</b>','18d1')
        view.driver_check.click()
        self.assertFalse(view.driver_check.isEnabled())
        view.check_drivers()
        self.wait(lambda:view.worker is None)
        collect.assert_called_once_with()
        self.assertEqual(view.driver_result.textFormat(),Qt.TextFormat.PlainText)
        self.assertEqual(view.driver_result.text(),'<b>22d9</b>\n18d1')
        collect.side_effect=RuntimeError('FAKE-SECRET')
        view.check_drivers()
        self.wait(lambda:view.worker is None)
        self.assertEqual(view.driver_result.text(),'驱动快照不可用')
        self.assertEqual((view.status.text(),view.qr.text()),(status,pairing))
        self.connect()
        self.assertFalse(view.driver_result.text())
        self.assertFalse(view.driver_check.isEnabled())
        view.check_drivers()
        self.assertEqual(collect.call_count,2)

    @patch('ce_connection_v3.aoa.driver_diagnostics.collect_driver_summary')
    def test_close_during_driver_snapshot(self, collect):
        gate=threading.Event()
        collect.side_effect=lambda: (gate.wait(2), ('late',))[1]
        self.view.check_drivers()
        self.view.close()
        self.assertTrue(self.view.closing)
        gate.set()
        self.wait(lambda:self.view.close_ready)
        self.assertNotIn('late',self.view.driver_result.text())

    @patch('ce_connection_v3.aoa.driver_diagnostics.collect_driver_summary',return_value=('snapshot',))
    def test_idle_guide(self, collect):
        view=self.view
        self.assertTrue(view.guide.text())
        self.assertEqual(view.guide.textFormat(),Qt.TextFormat.PlainText)
        view.refresh_devices()
        self.wait(lambda:view.worker is None)
        before=view.guide.text()
        with patch('ce_connection_v3.ui.window.connection_hint',return_value='snapshot hint') as hint:
            view.check_drivers()
            self.wait(lambda:view.worker is None)
            self.assertEqual(hint.call_args.kwargs['summary'],('snapshot',))
            self.assertEqual(view.guide.text(),'snapshot hint')
        view.devices.setCurrentIndex(0)
        self.assertNotEqual(view.guide.text(),before)
        self.assertFalse(view.driver_result.text())
        self.assertFalse(view.driver_summary)
        self.connect()
        self.assertTrue(view.guide.isHidden())

    def test_existing_accessory_guide(self):
        for pid in (0x2d00,0x2d01):
            self.view.device_cache=(DeviceInfo(0x18d1,pid,1,(1,),0,True,'ok',
                'AOA','android_accessory','usb_descriptor'),)
            self.view.rebuild_devices()
            self.assertIn('重新插拔',self.view.guide.text())
            self.assertFalse(self.view.connect_button.isEnabled())
            self.assertNotIn('点击连接',self.view.device_hint.text())
            from ..aoa import driver_diagnostics as d
            for state, expected in ((d.MISSING,'缺驱动'),(d.AMBIGUOUS,'不唯一')):
                self.view.driver_summary=(f'22d9:2764 · {d.ABSENT}',f'18d1:2d00 · {state}')
                self.view.update_controls()
                self.assertIn(expected,self.view.guide.text())
                self.assertNotIn('重新插拔',self.view.guide.text())

    def test_reconnect_once(self):
        self.connect()
        view=self.view
        ticket=NS(identity=NS(selector=DeviceSelector(0x18d1,0x2d00,1,(1,))))
        view.session.reconnect=ticket
        self.api.enumerate_devices=lambda **kw:(DeviceInfo(0x18d1,0x2d00,1,(1,),0,True,'ok',
                                      'AOA','android_accessory','usb_descriptor'),)
        view.disconnect_session()
        self.wait(lambda:view.worker is None)
        self.assertEqual(view.devices.currentText(),'NE2210')
        self.assertIn('上次连接',view.devices.itemData(1,Qt.ItemDataRole.ToolTipRole))
        self.assertIn('重连',view.device_hint.text())
        self.assertIn('18d1:2d00',view.devices.itemData(1,Qt.ItemDataRole.ToolTipRole))
        self.assertFalse(view.show_other.isHidden())
        self.assertTrue(view.connect_button.isEnabled())
        self.assertIn('重新扫码',view.guide.text())
        with patch('ce_connection_v3.protocol.certificates.ensure_identity',
                   return_value=(Path('fake-cert'),Path('fake-key'),Path('fake-id'))):
            view.connect_device()
            self.wait(lambda:view.worker is None)
        self.assertIs(view.session.options.reconnect,ticket)
        self.assertIsNone(view.reconnect)

    def test_disconnect_clears_before_refresh_and_does_not_select_replacement(self):
        self.connect()
        v=self.view
        ticket=NS(identity=NS(selector=DeviceSelector(0x18d1,0x2d00,1,(1,))))
        v.session.reconnect=ticket
        v.driver_summary=('old',)
        v.driver_result.setText('old')
        gate=threading.Event()
        entered=threading.Event()
        def identify(**kw):
            entered.set()
            gate.wait(2)
            return (DeviceInfo(1,2,1,(1,),0,True,'ok','Replacement','phone_candidate','pnp_topology'),)
        self.api.enumerate_devices=identify
        try:
            v.disconnect_session()
            self.wait(entered.is_set)
            self.assertEqual(v.devices.count(),0)
            self.assertEqual(v.device_cache,())
            self.assertFalse(v.driver_summary)
            self.assertFalse(v.driver_result.text())
            self.assertFalse(v.connect_button.isEnabled())
        finally:
            gate.set()
        self.wait(lambda:v.worker is None)
        self.assertIsNone(v.devices.currentData())
        self.assertFalse(v.connect_button.isEnabled())
        self.assertNotIn('原端口',v.devices.itemText(1))
        self.assertIs(v.reconnect,ticket)
        self.assertIn('刷新',v.device_hint.text())

    def test_idle_change_supersedes_refresh_without_reselecting(self):
        from dataclasses import replace
        v=self.view
        a=self.api.enumerate_devices()[1]
        entered,release=threading.Event(),threading.Event()
        calls=[]
        def enumerate_fake(**kw):
            calls.append(1)
            if len(calls)==1:
                entered.set()
                release.wait(2)
                return (a,)
            return (replace(a,display_name='Phone B'),)
        self.api.enumerate_devices=enumerate_fake
        v.refresh_devices()
        try:
            self.assertTrue(entered.wait(1))
            for _ in range(4):v.device_changed()
            self.assertFalse(v.connect_button.isEnabled())
        finally:
            release.set()
        v.device_change_due=0
        self.wait(lambda:len(calls)==2 and v.worker is None)
        self.assertEqual(v.devices.itemText(1),'Phone B')
        self.assertIsNone(v.devices.currentData())
        self.assertFalse(v.connect_button.isEnabled())
        self.assertNotIn('NE2210',v.device_hint.text())
        self.assertEqual(len(calls),2)

    def test_change_ignored_during_session(self):
        self.connect()
        self.view.device_changed()
        self.assertIsNone(self.view.device_change_due)
        self.assertFalse(self.view.qr.pixmap().isNull())

    def test_pending_drain_hides_material(self):
        def start(session):
            session.state='draining'
        with patch.object(FakeSession,'start',start), patch(
                'ce_connection_v3.protocol.certificates.ensure_identity',return_value=('cert','key','id')):
            v=self.view
            v.refresh_devices()
            self.wait(lambda:v.worker is None)
            v.connect_device()
            self.wait(lambda:v.worker is None)
            v.renew_pairing()
            self.assertFalse(v.renew.isEnabled())
            self.assertFalse(v.manual.toPlainText())
            self.assertTrue(v.qr.pixmap().isNull())
            self.assertEqual(v.session.renewals,0)
            v.session.state='awaiting_app'
            self.wait(lambda:v.worker is None and v.session.renewals==1)
            self.assertTrue(v.manual.toPlainText())

    def test_real_segno_qimage_pixels_no_serializer(self):
        payload=protocol.build_pairing_payload(DUMMY,expires_at_unix_ms=2000000000000)
        with patch.object(segno.QRCode,'save',side_effect=AssertionError('No serialization')):
            image=qr_image(payload)
        self.assertFalse(image.isNull())
        self.assertEqual(image.width(),image.height())
        self.assertEqual(image.width()%4,0)
        self.assertTrue(all(image.pixelColor(x,0).name()=='#ffffff' for x in range(image.width())))
        self.assertTrue(any(image.pixelColor(x,y).name()=='#000000' for y in range(16,image.height()-16,4) for x in range(16,image.width()-16,4)))
    def test_only_unique_identified_phone_is_preselected_not_connected(self):
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertEqual(self.view.devices.count(),2)
        self.assertIn('NE2210',self.view.devices.currentText())
        self.assertNotIn('VID',self.view.devices.currentText())
        self.assertEqual(self.view.devices.currentData().vid,0x22d9)
        self.assertTrue(self.view.connect_button.isEnabled())
        self.assertIsNone(self.view.session)
        self.view.show_other.setChecked(True)
        self.assertEqual(self.view.devices.count(),5)
        self.view.devices.setCurrentIndex(1) # hub row, displayed but not connectable
        self.assertIsNone(self.view.devices.currentData())
        self.assertFalse(self.view.connect_button.isEnabled())

    def test_unverified_phone_requires_unique_target_and_manual_selection(self):
        from dataclasses import replace
        phone=DeviceInfo(0x22d9,0x2764,1,(1,3),0,True,'protocol_probe_required',
                         'PRIVATE_SERIAL','unknown','pnp_topology')
        self.view.device_cache=(phone,)
        self.view.rebuild_devices()
        box=self.view.devices
        self.assertEqual(box.count(),2)
        self.assertIsNone(box.currentData())
        self.assertEqual(box.itemText(1),'Android 手机')
        for text in ('22d9:2764','总线 1','端口 1.3'):
            self.assertIn(text,box.itemData(1,Qt.ItemDataRole.ToolTipRole))
            self.assertNotIn(text,box.itemText(1))
        self.assertNotIn('PRIVATE_SERIAL',box.itemText(1)+box.itemData(1,Qt.ItemDataRole.ToolTipRole))
        self.assertIn('手动选择',self.view.device_hint.text())
        box.setCurrentIndex(1)
        self.assertTrue(self.view.connect_button.isEnabled())
        self.view.rebuild_devices()
        self.assertIsNone(box.currentData())
        self.view.device_cache=(phone,replace(phone,bus=2))
        self.view.show_other.setChecked(True)
        for index in (1,2):
            box.setCurrentIndex(index)
            self.assertIsNone(box.currentData())
            self.assertFalse(self.view.connect_button.isEnabled())
        self.view.device_cache=(replace(phone,identification_confidence='unknown'),)
        self.view.show_other.setChecked(False)
        self.assertEqual(box.count(),1)

    def test_identified_oem_never_inherits_name_or_preselection(self):
        for kind in ('phone_candidate','portable_candidate','android_accessory'):
            with self.subTest(kind=kind):
                phone=DeviceInfo(0x22d9,0x2764,1,(1,),0,True,'protocol_probe_required',
                                 'OnePlus_SN:PRIVATE',kind,'pnp_topology')
                self.view.device_cache=(phone,)
                self.view.rebuild_devices()
                box=self.view.devices
                self.assertEqual(box.count(),2)
                self.assertIsNone(box.currentData())
                self.assertIn('22d9:2764 · 总线 1 · 端口 1',box.itemData(1,Qt.ItemDataRole.ToolTipRole))
                self.assertNotIn('PRIVATE',box.itemText(1)+box.itemData(1,Qt.ItemDataRole.ToolTipRole))
                if kind=='portable_candidate':
                    self.assertIn('便携设备候选',self.view.device_hint.text())
                box.setCurrentIndex(1)
                self.assertTrue(self.view.connect_button.isEnabled())
                self.view.rebuild_devices()
                self.assertIsNone(box.currentData())

                from dataclasses import replace
                self.view.device_cache=(phone,replace(phone,bus=2))
                self.view.rebuild_devices()
                for i in (1,2):
                    self.assertNotIn('PRIVATE',box.itemText(i)+box.itemData(i,Qt.ItemDataRole.ToolTipRole))
                    self.assertIsNone(box.itemData(i))

    def test_same_model_multiple_phones_require_explicit_choice(self):
        phones=(DeviceInfo(1,1,1,(1,),0,True,'protocol_probe_required','NE2210','phone_candidate','pnp_topology'),
                DeviceInfo(1,1,1,(2,),0,True,'protocol_probe_required','NE2210','phone_candidate','pnp_topology'))
        self.api.enumerate_devices=lambda **kw:phones
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertIsNone(self.view.devices.currentData())
        self.assertFalse(self.view.connect_button.isEnabled())
        self.assertEqual(self.view.status.text(),self.view.device_hint.text())
        self.assertIn('请明确选择',self.view.status.text())
        self.assertNotIn('点击连接',self.view.status.text())
        self.assertIn('设备 1',self.view.devices.itemText(1))
        self.assertIn('设备 2',self.view.devices.itemText(2))
        self.view.devices.setCurrentIndex(2)
        self.assertEqual(self.view.devices.currentData().ports,(2,))
        self.assertIsNone(self.view.session)

    def test_2765_requires_selection_and_hides_untrusted_name(self):
        unknown=DeviceInfo(0x22d9,0x2765,1,(1,),0,True,'protocol_probe_required',
                           '<b>NE2210</b>\u202e\n','unknown','unknown')
        self.api.enumerate_devices=lambda **kw:(unknown,)
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertEqual(self.view.devices.count(),2)
        self.assertIn('手动选择',self.view.device_hint.text())
        self.assertEqual(self.view.status.text(),self.view.device_hint.text())
        self.assertNotIn('点击连接',self.view.status.text())
        self.assertNotIn('稍后',self.view.device_hint.text())
        self.assertFalse(self.view.connect_button.isEnabled())
        self.view.show_other.setChecked(True)
        self.assertEqual(self.view.devices.count(),2)
        self.assertIsNone(self.view.devices.currentData())
        label=self.view.devices.itemText(1)
        self.assertNotIn('<',label);self.assertNotIn('\u202e',label);self.assertNotIn('\n',label)
        self.assertEqual(label,'Android 手机')
        self.assertIn('22d9:2765',self.view.devices.itemData(1,Qt.ItemDataRole.ToolTipRole))
        self.view.devices.setCurrentIndex(1)
        self.assertEqual(self.view.devices.currentData(),DeviceSelector(unknown.vid,unknown.pid,unknown.bus,unknown.ports))
        self.assertTrue(self.view.connect_button.isEnabled())
        self.assertIsNone(self.view.session)
        from dataclasses import replace
        named=replace(unknown, identification_confidence='pnp_topology',display_name='OnePlus 10 Pro')
        self.view.device_cache=(named,)
        self.view.rebuild_devices()
        self.assertIsNone(self.view.devices.currentData())
        self.assertEqual('OnePlus 10 Pro',self.view.devices.itemText(1))
        self.view.device_cache=(named,replace(named,bus=2))
        self.view.rebuild_devices()
        self.assertTrue(all(self.view.devices.itemData(i) is None for i in (1,2)))

    def test_cold_identification_waits_only_in_worker_and_populates_once(self):
        entered=threading.Event();release=threading.Event();calls=[]
        original=self.api.enumerate_devices
        def identify(*,wait_for_metadata=False):
            calls.append((wait_for_metadata,threading.current_thread() is threading.main_thread()))
            entered.set()
            if not release.wait(2):raise AssertionError('offline fixture not released')
            return original()
        self.api.enumerate_devices=identify
        self.view.refresh_devices()
        try:
            self.assertTrue(entered.wait(1))
            self.app.processEvents()
            self.assertIn('正在识别',self.view.device_hint.text())
            self.assertFalse(self.view.connect_button.isEnabled())
            self.assertFalse(self.view.refresh.isEnabled())
            self.assertIsNotNone(self.view.worker)
        finally:release.set()
        self.wait(lambda:self.view.worker is None)
        self.assertEqual(calls,[(True,False)])
        self.assertIn('NE2210',self.view.devices.currentText())
        self.assertIsNone(self.view.session)

    def test_wpd_only_is_portable_candidate_and_not_preselected(self):
        device=DeviceInfo(1,2,1,(1,),0,True,'protocol_probe_required',
                          'NE2210','portable_candidate','pnp_topology')
        self.api.enumerate_devices=lambda **kw:(device,)
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertEqual(self.view.devices.count(),2)
        self.assertIn('便携设备候选',self.view.devices.itemText(1))
        self.assertNotIn('手机候选',self.view.devices.itemText(1))
        self.assertIsNone(self.view.devices.currentData())
        self.assertIn('相机',self.view.device_hint.text())
        self.assertIsNone(self.view.session)

    def test_connect_renew_uses_real_qr_payload(self):
        self.connect()
        parsed=protocol.parse_pairing_payload(self.view.manual.toPlainText())
        self.assertEqual(parsed.channel_id,DUMMY.channel_id)
        self.assertEqual(parsed.token,'A'*26)
        self.assertTrue(self.view.renew.isEnabled())
        self.view.renew_pairing()
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.wait(lambda:self.view.worker is None)
        self.assertEqual(protocol.parse_pairing_payload(self.view.manual.toPlainText()).token,'B'*26)
    def test_terminal_error_invalidates_qr_and_renew(self):
        self.connect()
        self.view.session.state='stopped'
        self.view.handle_event(NS(kind='error',metadata={'code':'tls'}))
        self.view.update_controls()
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.manual.toPlainText(),'')
        self.assertFalse(self.view.renew.isEnabled())
        self.assertIn('失效',self.view.qr.text())
        self.assertIn('[tls]',self.view.status.text())
        self.assertNotIn('证书校验失败',self.view.status.text())
        self.assertTrue(self.view.decoder.paused)
        self.assertIsNone(self.view.token)
    def test_qr_errors_are_distinct_and_no_secret_is_echoed(self):
        with patch.object(protocol,'build_pairing_payload',side_effect=ValueError('FAKE-SECRET')):
            self.assertFalse(self.view.show_pairing(DUMMY))
        self.assertEqual(self.view.last_error,'qr_payload')
        with patch('ce_connection_v3.ui.window.qr_image',side_effect=RuntimeError('FAKE-SECRET')):
            self.assertFalse(self.view.show_pairing(DUMMY))
        self.assertEqual(self.view.last_error,'qr_render')
        self.assertEqual(self.view.deadline,0)
        self.assertEqual(self.view.manual.toPlainText(),'')
        self.assertNotIn('FAKE-SECRET',self.view.logs.toPlainText()+self.view.status.text())
    def test_application_inactive_is_clearing_not_generation_error(self):
        self.connect()
        self.view.application_state(Qt.ApplicationState.ApplicationInactive)
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.manual.toPlainText(),'')
        self.assertIsNone(self.view.last_error)
        self.assertIn('已隐藏',self.view.qr.text())
    def test_worker_error_preserves_fixed_code(self):
        def denied():raise NetworkError('usb_permission')
        self.view.job('connect',denied)
        self.wait(lambda:self.view.worker is None)
        self.assertEqual(self.view.last_error,'usb_permission')
        self.assertFalse(self.view.renew.isEnabled())


    def test_identified_accessory_with_unavailable_interface_is_visible_but_blocked(self):
        accessory=DeviceInfo(0x18d1,0x2d01,1,(1,),0,True,'protocol_probe_required',
                             'Android Accessory Interface','android_accessory','pnp_topology',driver_status='missing')
        self.api.enumerate_devices=lambda **kw:(accessory,)
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertEqual(self.view.devices.currentText().count('Android'),1)
        self.assertNotIn('NE2210',self.view.devices.currentText())
        self.assertIsNone(self.view.devices.currentData())
        self.assertFalse(self.view.connect_button.isEnabled())
        self.assertEqual(self.view.devices.currentText(),'Android 手机')
        self.assertIn('AOA数据接口驱动未准备',self.view.devices.itemData(1,Qt.ItemDataRole.ToolTipRole))
        self.assertIn('驱动',self.view.device_hint.text())
        self.assertEqual(self.view.status.text(),self.view.device_hint.text())
        self.assertIn('连接已禁用',self.view.status.text())
        self.assertNotIn('手动选择',self.view.guide.text())
        self.assertNotIn('点击连接',self.view.status.text())
        self.assertNotIn('管理流程',self.view.status.text())
        self.assertIsNone(self.view.session)

    def test_refresh_failure_does_not_leave_identifying_label(self):
        def unavailable(**kw):raise NetworkError('usb_unavailable')
        self.api.enumerate_devices=unavailable
        self.view.refresh_devices();self.wait(lambda:self.view.worker is None)
        self.assertIn('识别失败',self.view.device_hint.text())
        self.assertNotIn('正在识别',self.view.devices.currentText())
        self.assertFalse(self.view.connect_button.isEnabled())
        self.assertEqual(self.view.last_error,'usb_unavailable')

    def test_expiry_clears_qr_and_manual_payload(self):
        self.connect()
        self.view.deadline=time.monotonic()-1
        self.view.tick()
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.manual.toPlainText(),'')
        self.assertIn('已过期',self.view.qr.text())

    def test_missing_driver_after_switch_survives_stopped(self):
        self.connect()
        self.view.session.state='stopped'
        self.view.handle_event(NS(kind='error',metadata={'code':'usb_driver_missing','operation':'usb_open'}))
        self.view.handle_event(NS(kind='stopped',metadata={}))
        self.view.update_controls()
        self.assertIn('手机已进入 Android 配件模式，Windows 缺少 AOA 数据接口驱动。请断开后检查 Android Accessory Interface。',self.view.status.text())
        self.assertIn('usb_driver_missing operation=usb_open',self.view.logs.toPlainText())
        self.assertFalse(self.view.renew.isEnabled())
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.manual.toPlainText(),'')

    def test_timeout_diagnostics_survive_stop_and_disconnect(self):
        self.connect()
        data=dict(code='timeout',operation='protocol',phase='awaiting_projection',
                  failure_point='inbound_idle',last_message_type=5,configs=0,
                  frames_received=0,frames_accepted=0,rx_ping=1,rx_pong=2,
                  tx_ping=3,tx_pong=4,pending_bytes=0,buffered_bytes=8,last_complete_age_ms=5012,
                  read_stage='header',rx_messages=7,tx_messages=9,rx_plain_bytes=1024,
                  rx_polls_expired=41,token='DO-NOT-LOG')
        self.view.session.state='stopped'
        self.view.session.drain_events=lambda:[NS(kind='error',metadata=data),
            NS(kind='status',metadata={'state':'stopped'}),
            NS(kind='stopped',metadata={'failure_point':'none','phase':'paired'})]
        self.view.tick()
        self.view.disconnect_session()
        self.wait(lambda:self.view.worker is None)
        for text in (self.view.status.text(),self.view.logs.toPlainText()):
            for key,value in data.items():
                if key not in ('code','operation','token'):self.assertIn(f'{key}={value}',text)
            self.assertNotIn('DO-NOT-LOG',text)
        self.assertFalse(self.view.capture.isEnabled())

    def test_final_drain_preserves_first_failure(self):
        self.connect()
        v=self.view
        v.metrics.setText('last sample')
        v.session.drain_events=lambda:[
            NS(kind='control',metadata=dict(enabled=True)),
            NS(kind='error',metadata=dict(code='timeout',failure_point='usb_write')),
            NS(kind='error',metadata=dict(code='internal')),
            NS(kind='stopped',metadata=dict(reason='error',first_error='timeout'))]
        v.disconnect_session()
        self.wait(lambda:v.worker is None)
        self.assertFalse(v.control_allowed)
        self.assertEqual(v.last_error,'timeout')
        self.assertIn('usb_write',v.status.text())
        self.assertEqual(v.metrics.text(),'last sample')
        v.refresh_devices()
        self.wait(lambda:v.worker is None)
        self.assertIn('usb_write',v.status.text())

    def test_diagnostic_fields_reject_untrusted_values(self):
        from .window import diagnostic_fields
        self.assertEqual(diagnostic_fields(dict(origin='DO-NOT-LOG',phase='x'*200,
            failure_point=['auth_deadline'],tx_ping=True,rx_ping=-1,rx_pong=2**80,
            last_message_type=256,frames_received='0',payload=b'fake')), '')
        self.assertIn('origin=peer',diagnostic_fields(dict(origin='peer')))
        for stage in ('none','header','body'):
            self.assertEqual(diagnostic_fields(dict(read_stage=stage)),f'read_stage={stage}')
        self.assertEqual(diagnostic_fields(dict(read_stage='SECRET',rx_messages=True,
            tx_messages=-1,rx_plain_bytes=2**64,rx_polls_expired='42')), '')

    def test_custom_target_and_lock(self):
        v=self.view
        controls=(v.edge,v.fps,v.mbps)
        def values():return tuple(c.currentData() for c in controls)
        self.assertEqual(values(),(1280,30,4))
        v.preset.setCurrentIndex(0)
        self.assertEqual(values(),(1920,60,8))
        for rate in (12,16,20):
            v.mbps.setCurrentIndex(v.mbps.findData(rate))
            self.assertEqual(values(),(1920,60,rate))
            self.assertEqual(v.preset.currentIndex(),2)
        v.fps.setCurrentIndex(0)
        self.assertEqual(values(),(1920,30,20))
        v.preset.setCurrentIndex(1)
        self.assertEqual(values(),(1280,30,4))
        v.preset.setCurrentIndex(0)
        v.mbps.setCurrentIndex(v.mbps.findData(16))
        self.connect()
        self.assertFalse(any(c.isEnabled() for c in (*controls,v.preset)))
        calls=[]
        v.session.request_start=lambda **s:calls.append(s)
        v.session.state='paired'
        v.tick()
        self.wait(lambda:v.worker is None)
        self.assertEqual(calls,[dict(max_size=1920,max_fps=60,bit_rate=16000000)])
        self.assertEqual(v.quality.latest['request_bps'],16000000)

    def test_pairing_auto_start_and_blocks_duplicate(self):
        self.connect()
        calls=[]
        self.view.session.request_start=lambda **settings:calls.append(settings)
        self.view.session.state='paired'
        self.view.session.drain_events=lambda:[NS(kind='paired',metadata={})]*2
        self.view.tick()
        self.wait(lambda:self.view.worker is None)
        self.view.handle_event(NS(kind='status',metadata={'state':'paired'}))
        self.assertFalse(self.view.capture.isEnabled())
        self.view.start_capture()
        self.assertEqual(calls,[dict(max_size=1280,max_fps=30,bit_rate=4000000)])
        self.assertIn('ui_start_queued',self.view.logs.toPlainText())
        self.assertIn('手机确认',self.view.status.text())
        self.view.session.state='awaiting_projection'
        self.view.session.drain_events=lambda:[NS(kind='status',metadata=dict(
            state='awaiting_projection',reason='permission_denied',projection_granted=False))]
        self.view.tick()
        self.assertIn('手动申请',self.view.status.text())
        self.assertEqual(len(calls),1)

    def test_paired_and_stopped_same_batch_never_starts(self):
        self.connect()
        calls=[]
        self.view.session.request_start=lambda **settings:calls.append(settings)
        self.view.session.state='paired'
        self.view.session.drain_events=lambda:[NS(kind='paired',metadata={}),NS(kind='stopped',metadata={})]
        self.view.tick()
        self.assertEqual(calls,[])
        self.assertIsNone(self.view.worker)

    def test_start_failure_only_retries_manually(self):
        self.connect()
        calls=[]
        def send(**settings):
            calls.append(settings)
            if len(calls)==1:raise NetworkError('busy')
        v=self.view
        v.session.request_start=send
        v.session.state='paired'
        v.tick()
        self.wait(lambda:v.worker is None)
        v.tick()
        self.assertEqual(len(calls),1)
        self.assertTrue(v.capture.isEnabled())
        v.handle_event(NS(kind='paired',metadata={}))
        self.assertIn('手动重试',v.status.text())
        v.capture.click()
        self.wait(lambda:v.worker is None)
        self.assertEqual(len(calls),2)
        self.assertTrue(v.capture_queued)
        v.handle_event(NS(kind='status',metadata=dict(state='awaiting_projection',reason='permission_denied')))
        self.assertIn('手动申请',v.status.text())
        self.assertIsNone(v.last_error)

    def test_history_and_fresh_model_collision(self):
        v=self.view
        v.reconnect=NS(identity=NS(selector=DeviceSelector(0x18d1,0x2d00,1,(1,))))
        v.history_name='OnePlus 10 Pro'
        v.device_cache=(DeviceInfo(0x18d1,0x2d00,1,(1,),0,True,'ok',
                                   'Android Accessory','android_accessory','usb_descriptor'),
                        DeviceInfo(0x22d9,0x2765,1,(2,),0,True,'ok',
                                   'OnePlus 10 Pro','portable_candidate','pnp_topology'))
        v.rebuild_devices()
        self.assertEqual([v.devices.itemText(i) for i in (1,2)],
                         ['OnePlus 10 Pro（设备 1）','OnePlus 10 Pro（设备 2）'])
        self.assertIsNone(v.devices.currentData())
        self.assertNotIn('上次连接',v.devices.itemData(2,Qt.ItemDataRole.ToolTipRole))
        v.history_name=None
        v.rebuild_devices()
        self.assertEqual(v.devices.itemText(1),'Android 手机')

    def test_quality_geometry_bitrate_and_stop(self):
        from PySide6.QtGui import QImage
        self.connect()
        v=self.view
        v.session.state='streaming'
        v.session.diagnostics_snapshot=lambda:{}
        logged=[]
        v.monitor=NS(failed=False,record=lambda kind,data:logged.append((kind,data)))
        config=NS(generation=1,width=1280,height=720,display_width=2400,display_height=1080)
        image=QImage(1200,700,QImage.Format.Format_RGB888)
        image.fill(0)
        v.decoder.take_timed=lambda:((1,image,time.perf_counter_ns()-5_000_000,1280,720),None)
        v.handle_event(NS(kind='video_config',metadata={'config':config}))
        v.transport_rates.previous=None
        for i in (1,2):
            network=NetworkMetrics(i*1_000_000_000,1,1,i,i,i*500_000,3,4,5,0,0,0)
            v.session.metrics_snapshot=lambda:network
            v.metrics_due=0
            v.update_metrics()
        sample=logged[-1][1]
        self.assertEqual((sample['source_w'],sample['config_w'],sample['decoded_w'],sample['content_w']),(2400,1280,1280,1200))
        self.assertEqual((sample['request_max_size'],sample['rx_video_bps']),(1280,4_000_000))
        self.assertLess(sample['draw_h'],sample['physical_h'])
        v.scene.setCurrentIndex(2)
        self.assertEqual(logged[-1][0],'segment')
        for key,n in (('backpressure_events',3),('idr_requests',4),('idr_received',5)):
            self.assertEqual(logged[-1][1][key],n)
        v.handle_event(NS(kind='stopped',metadata={'reason':'user'}))
        self.assertEqual(logged[-1][1]['run_process_count'],1)
        self.assertEqual(logged[-1][1]['scene'],2)

    def test_new_core_errors_and_operation_are_preserved_safely(self):
        for code in ('identity_files','identity_permissions','identity_id','identity_certificate','tls_context','usb_hub','usb_internal','usb_control'):
            self.view.fail(code,'usb_open')
            self.assertEqual(self.view.last_error,code)
        self.view.fail('usb_internal','usb_open')
        self.assertIn('operation=usb_open',self.view.logs.toPlainText())
        self.view.fail('tls','FAKE-SECRET')
        self.assertNotIn('FAKE-SECRET',self.view.logs.toPlainText()+self.view.status.text())

if __name__=='__main__':unittest.main()
