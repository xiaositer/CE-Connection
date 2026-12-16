"""Offline fixtures only. No native snapshot, device access or driver changes."""
import unittest
from unittest.mock import patch

from ce_connection_v3.aoa import driver_diagnostics as diag


OEM = dict(instance=r'USB\VID_22D9&PID_2764\PRIVATE', name='PRIVATE',
           service='WUDFWpdMtp', inf='wpdmtp.inf', problem=0, **{'class': 'WPD'})
AOA = dict(instance=r'usb\vid_18d1&pid_2d00\PRIVATE', service='WINUSB',
           inf='PRIVATE.inf', problem=0)


class DriverSummaryTests(unittest.TestCase):
    def test_fixed_labels_only(self):
        result = diag.summarize_drivers([AOA, OEM])
        self.assertEqual(result, ('22d9:2764 · 原生 MTP', '18d1:2d00 · 已绑定 WinUSB'))
        self.assertIn('WinUSB', diag.summarize_drivers([dict(AOA, instance=OEM['instance'])])[0])

    def test_only_exact_roots(self):
        rows = [dict(AOA, instance=i) for i in (
            r'USB\VID_18D1&PID_2D00&MI_00\PRIVATE', r'USB\VID_18D1&PID_2D01\PRIVATE',
            r'USB\VID_22D9&PID_27640\PRIVATE', r'SWD\WPD\PRIVATE')]
        self.assertTrue(all('未发现' in line for line in diag.summarize_drivers(rows)))

    def test_ambiguity_and_missing(self):
        rows = [OEM, dict(OEM, instance=OEM['instance']+'2'), dict(AOA, problem=28, service=None, inf=None)]
        first, second = diag.summarize_drivers(rows)
        self.assertIn('歧义', first)
        self.assertIn('28', second)
        self.assertNotIn('PRIVATE', first+second)

    def test_conflicting_problem_28(self):
        for root, index in ((OEM, 0), (AOA, 1)):
            for fields in ({}, dict(service=None), dict(inf=None)):
                line = diag.summarize_drivers([dict(root, problem=28, **fields)])[index]
                self.assertIn('未知', line)
                self.assertNotIn('未安装', line)

    def test_incomplete_or_unknown(self):
        for fields in (dict(problem=False), dict(problem='0'), dict(service='PRIVATE'),
                       dict(inf=None), dict(problem=10)):
            line = diag.summarize_drivers([dict(AOA, **fields)])[1]
            self.assertIn('未知', line)
            self.assertNotIn('PRIVATE', line)

    def test_collector_boundary(self):
        for rows in ((), None, [{}], [OEM, None]):
            self.assertEqual(diag.summarize_drivers(rows), ('当前 PnP 快照不可用。',))
        with patch.object(diag.metadata, '_collect', side_effect=TimeoutError('PRIVATE')) as collect:
            self.assertEqual(diag.collect_driver_summary(), ('当前 PnP 快照不可用。',))
            collect.assert_called_once_with()
        with patch.object(diag.metadata, '_collect', return_value=(OEM,)) as collect:
            self.assertEqual(diag.collect_driver_summary(), diag.summarize_drivers([OEM]))
            collect.assert_called_once_with()
