"""Synthetic snapshots only. All launch paths mocked."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import driver_wizard as w

MTP = dict(instance=r'USB\VID_22D9&PID_2764\DUMMY123',paths=[w.PORT,'ACPI(x)'],
           service='WUDFWpdMtp', inf='wpdmtp.inf', problem=0, **{'class':'WPD'})
AOA = dict(instance=r'USB\VID_18D1&PID_2D00\DUMMY123',paths=[w.PORT],problem=28)


class WizardChecks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(w,'BASE',Path(folder.name)/'local'))
        self.collect = self.enterContext(patch.object(w.metadata,'_collect',return_value=(MTP,)))
        self.enterContext(patch.object(w.getpass,'getpass',return_value='DUMMY123'))
        self.confirm = self.enterContext(patch('builtins.input',return_value=w.OEM))
        self.launch = self.enterContext(patch.object(w.subprocess,'run'))
        self.mmc = self.enterContext(patch.object(w.subprocess,'Popen'))
        self.enterContext(patch('builtins.print'))
        self.exe = Path(folder.name)/'fake app.exe'
        self.exe.write_bytes(b'no program')
        self.launch.return_value.returncode=0

    def test_scope(self):
        for rows in ((),(MTP,MTP),(MTP,AOA),(dict(MTP,paths=['USB(2)']),),
                     (dict(MTP,instance=MTP['instance']+'X'),),
                     (dict(MTP,problem=10),),(dict(MTP,instance=AOA['instance'].replace('2D00','2D01')),)):
            self.collect.return_value=rows
            with self.assertRaises(ValueError):
                w.run('install',str(self.exe))
        self.launch.assert_not_called()

    def test_recheck(self):
        self.collect.side_effect=[(MTP,),(AOA,)]
        with self.assertRaises(ValueError):
            w.run('install',str(self.exe))
        self.launch.assert_not_called()

    def test_cancel(self):
        self.confirm.return_value=''
        with self.assertRaises(ValueError):
            w.run('install',str(self.exe))
        self.launch.assert_not_called()

    def test_baseline_and_verify(self):
        with self.assertRaises(ValueError):
            w.run('verify')
        w.run('install',str(self.exe))
        self.launch.assert_called_once()
        w.run('verify')
        w.run('restore')
        self.mmc.assert_called_once()
        self.collect.return_value=(dict(MTP,instance=MTP['instance']+'Z'),)
        with self.assertRaises(ValueError):
            w.run('check')

    def test_accessory(self):
        self.collect.return_value=(AOA,)
        self.confirm.return_value=w.AOA
        w.run('install',str(self.exe))
        self.launch.assert_called_once()
        with self.assertRaises(ValueError):
            w.run('restore')
        self.mmc.assert_not_called()

    def test_libusbk_recovery_only(self):
        row = dict(MTP, service='libusbK', inf='oem123.inf', **{'class':'libusbK'})
        self.collect.return_value=(row,)
        w.run('check')
        w.run('restore')
        self.mmc.assert_called_once()
        for mode in ('install','verify'):
            with self.assertRaises(ValueError):
                w.run(mode,str(self.exe))
        self.launch.assert_not_called()
        self.assertFalse(list(w.BASE.glob('*.json')))
        for invalid in (dict(row,problem=28),dict(row,inf='vendor.inf'),
                        dict(row,instance=AOA['instance']),dict(row,paths=['USB(2)']),
                        dict(row,instance=MTP['instance']+'X')):
            self.collect.return_value=(invalid,)
            with self.assertRaises(ValueError):
                w.run('restore')
        self.mmc.assert_called_once()

    def test_signature_and_path(self):
        with self.assertRaises(ValueError):
            w.open_zadig(r'..\x.exe')
        self.launch.assert_not_called()
        for result in (2,3):
            self.launch.return_value.returncode=result
            with self.assertRaises(ValueError):
                w.open_zadig(str(self.exe))
        script=self.launch.call_args.args[0][-1]
        self.assertLess(script.index('Get-AuthenticodeSignature'),script.index('Start-Process'))
        self.assertNotIn(str(self.exe),script)
        self.assertIn('Akeo Consulting',script)


if __name__ == '__main__':
    unittest.main()
