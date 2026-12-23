"""Pure fixture matching only: no PnP subprocess, USB open or vendor requests."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import json
from ce_connection_v3.aoa.metadata import clean_name, match_hints, enrich_devices
from ce_connection_v3.aoa.usb import DeviceInfo


def device(bus=1,vid=0x1234,pid=0x5678):
    return DeviceInfo(vid,pid,bus,(1,),0,True,'protocol_probe_required')


def rows(root='PCIROOT(0)#PCI(1400)',instance=r'USB\VID_1234&PID_5678\A'):
    return [dict(instance=instance,name='USB Composite Device',parent='',paths=[root+'#USBROOT(0)#USB(1)'],**{'class':'USB'}),
            dict(instance=instance+'&MI_00',name='MTP',parent=instance,paths=[],**{'class':'USB'}),
            dict(instance='SWD\\WPD\\A',name='NE2210',parent=instance+'&MI_00',paths=[],**{'class':'WPD'})]


class MetadataTests(unittest.TestCase):
    def test_collect_uses_one_bounded_native_snapshot_not_powershell(self):
        import ce_connection_v3.aoa.metadata as module
        fixture=rows()
        proc=SimpleNamespace(returncode=0,stdout=json.dumps(fixture).encode())
        with patch.object(module.subprocess,'run',return_value=proc) as run:
            self.assertEqual(module._collect(),tuple(fixture))
        self.assertEqual(run.call_count,1)
        args=run.call_args.args[0]
        self.assertEqual(args[0],module.sys.executable)
        self.assertEqual(args[-1],'--pnp-snapshot')
        self.assertNotIn('powershell.exe',args)
        self.assertEqual(run.call_args.kwargs['timeout'],6)

    def test_current_port_chain_does_not_match_stale_selector(self):
        fixture=rows()
        fixture[0]['paths']=['PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(13)']
        fixture[2]['name']='OnePlus 10 Pro'
        self.assertEqual(match_hints((device(),),fixture)[0].identification_confidence,'unknown')
        current=DeviceInfo(0x1234,0x5678,1,(13,),0,True,'protocol_probe_required')
        self.assertEqual(match_hints((current,),fixture)[0].display_name,'OnePlus 10 Pro')

    def test_pythonw_uses_hidden_same_environment_console_reader(self):
        import ce_connection_v3.aoa.metadata as module
        with patch.object(module.sys,'executable',r'C:\isolated\Scripts\pythonw.exe'), patch.object(module.Path,'is_file',return_value=True):
            self.assertEqual(module._reader_python(),r'C:\isolated\Scripts\python.exe')
        with patch.object(module.sys,'executable',r'C:\isolated\Scripts\pythonw.exe'), patch.object(module.Path,'is_file',return_value=False):
            with self.assertRaises(OSError):
                module._reader_python()

    def test_unique_topology_and_wpd_descendant_keeps_system_model(self):
        result=match_hints((device(),),rows())[0]
        self.assertEqual((result.display_name,result.device_kind,result.identification_confidence),('NE2210','portable_candidate','pnp_topology'))

    def test_standalone_wpd_root_requires_unique_topology_and_class(self):
        root=rows(instance=r'USB\VID_22D9&PID_2764\A')[0]
        root.update(name='OnePlus 10 Pro')
        phone=device(vid=0x22d9,pid=0x2764)
        self.assertEqual(match_hints((phone,),[root])[0].device_kind,'unknown')
        root['class']='WPD'
        result=match_hints((phone,),[root])[0]
        self.assertEqual((result.display_name,result.device_kind,result.identification_confidence),
                         ('OnePlus 10 Pro','portable_candidate','pnp_topology'))
        other=device(bus=2,vid=0x22d9,pid=0x2764)
        self.assertTrue(all(d.device_kind=='unknown' for d in match_hints((phone,other),[root])))

    def test_same_ports_on_two_controllers_are_unknown(self):
        data=rows()+rows('PCIROOT(0)#PCI(1500)',r'USB\VID_1234&PID_5678\B')
        self.assertEqual(match_hints((device(),),data)[0].identification_confidence,'unknown')
        self.assertTrue(all(d.device_kind=='unknown' for d in match_hints((device(1),device(2)),rows())))

    def test_no_match_or_no_phone_evidence_does_not_invent_android(self):
        self.assertEqual(match_hints((device(vid=0x9999),),rows())[0].display_name,'未知设备')
        self.assertEqual(match_hints((device(),),rows()[:1])[0].device_kind,'unknown')

    def test_accessory_descriptor_is_explicit_but_does_not_require_pnp(self):
        value=match_hints((device(vid=0x18d1,pid=0x2d00),),())[0]
        self.assertEqual((value.device_kind,value.identification_confidence),('android_accessory','usb_descriptor'))

    def test_names_are_bounded_and_no_external_reader_is_called(self):
        self.assertEqual(clean_name('NE\x002210\u202e\n test'),'NE2210 test')
        self.assertLessEqual(len(clean_name('x'*1000)),80)
        with patch('ce_connection_v3.aoa.metadata._snapshot',return_value=()), patch('ce_connection_v3.aoa.metadata.subprocess.run') as process:
            self.assertEqual(enrich_devices((device(),))[0].identification_confidence,'unknown')
            process.assert_not_called()

    def test_direct_accessory_driver_requires_unique_root_and_winusb(self):
        phone=device(vid=0x18d1,pid=0x2d00)
        root=rows(instance=r'USB\VID_18D1&PID_2D00\X')[0]
        for problem,service,inf,expected in (
                (28,None,None,'missing'),(0,'WinUSB','oem7.inf','bound'),
                (0,'usbccgp','usb.inf','unknown'),(28,'WinUSB',None,'unknown')):
            root.update(problem=problem,service=service,inf=inf)
            self.assertEqual(match_hints((phone,),[root])[0].driver_status,expected)
        root.update(problem=28,service=None,inf=None)
        self.assertEqual(match_hints((phone,),[root,root])[0].driver_status,'unknown')
        root['instance']=r'USB\VID_18D1&PID_2D01\X'
        composite=device(vid=0x18d1,pid=0x2d01)
        self.assertEqual(match_hints((composite,),[root])[0].driver_status,'unknown')

    def test_accessory_missing_data_driver_is_not_hidden_by_adb_driver(self):
        root=r'USB\VID_18D1&PID_2D01\X'
        data=rows(instance=root)
        data[1].update(instance=r'USB\VID_18D1&PID_2D01&MI_00\IFACE',name='Android Accessory Interface',problem=28,inf=None,service=None)
        data.append(dict(instance=root+'&MI_01',parent=root,name='ADB',problem=0,inf='winusb.inf',service='WinUSB'))
        value=match_hints((device(vid=0x18d1,pid=0x2d01),),data)[0]
        self.assertEqual((value.display_name,value.device_kind,value.driver_status),('Android Accessory Interface','android_accessory','missing'))

    def test_explicit_refresh_replaces_cached_same_port_name_and_fails_closed(self):
        import ce_connection_v3.aoa.metadata as module
        a,b=rows(),rows()
        a[-1]['name']='A'
        b[-1]['name']='B'
        with patch.object(module.os,'name','nt'), patch.object(module,'_collect',side_effect=[a,b,OSError()]) as collect:
            names=[enrich_devices((device(),),wait=True)[0].display_name for _ in range(3)]
            self.assertEqual(names,['A','B','未知设备'])
            self.assertEqual(collect.call_count,3)

    def test_switch_snapshot_is_private_and_honors_cancellation(self):
        import ce_connection_v3.aoa.metadata as module
        import threading
        cancel=threading.Event()
        cancel.set()
        with patch.object(module.os,'name','nt'),patch.object(module,'_rows',('display',)),patch.object(module,'_collect',return_value=rows()) as collect:
            self.assertFalse(module.fresh_accessory_hints((device(),),cancel))
            collect.assert_not_called()
            cancel.clear()
            self.assertEqual(module.fresh_accessory_hints((device(),),cancel)[0].display_name,'NE2210')
            self.assertEqual(module._rows,('display',))

    def test_timeout_abandons_snapshot(self):
        import ce_connection_v3.aoa.metadata as module
        from unittest.mock import Mock
        ready=Mock()
        ready.wait.return_value=False
        with patch.object(module.os,'name','nt'),patch.object(module,'_ready',ready),patch.object(module,'_start_locked',return_value=ready):
            self.assertEqual(enrich_devices((device(),),wait=True)[0].display_name,'未知设备')
            ready.wait.assert_called_once_with(8)
            with patch.object(module,'_collect',return_value=rows()):
                module._refresh(ready)
            self.assertFalse(module._rows)

    def test_late_background_result_cannot_replace_new_refresh(self):
        import threading
        import ce_connection_v3.aoa.metadata as module
        entered,release=threading.Event(),threading.Event()
        def collect():
            data=rows()
            if not entered.is_set():
                entered.set()
                release.wait(2)
                data[-1]['name']='LateA'
            else:
                data[-1]['name']='B'
            return data
        with patch.object(module.os,'name','nt'), patch.object(module,'_collect',side_effect=collect), patch.object(module,'_due',0):
            try:
                module._snapshot()
                self.assertTrue(entered.wait(1))
                old=next(t for t in threading.enumerate() if t.name=='ce-v3-pnp-display')
                self.assertEqual(enrich_devices((device(),),wait=True)[0].display_name,'B')
            finally:
                release.set()
            old.join(1)
            self.assertEqual(enrich_devices((device(),))[0].display_name,'B')


if __name__=='__main__':
    unittest.main()
