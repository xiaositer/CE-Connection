"""Pure fixtures for first-connection guidance."""
import unittest
from unittest.mock import patch

from ..aoa.driver_diagnostics import summarize_drivers
from .connection_guide import connection_hint


OEM = dict(instance=r'USB\VID_22D9&PID_2764\PRIVATE', service='WUDFWpdMtp',
           inf='wpdmtp.inf', problem=0, **{'class': 'WPD'})
AOA = dict(instance=r'USB\VID_18D1&PID_2D00\PRIVATE', service='WinUSB',
           inf='PRIVATE.inf', problem=0)


class ConnectionGuideTests(unittest.TestCase):
    def test_actions(self):
        self.assertIn('手动选择', connection_hint(ready=False, has_candidates=True))
        self.assertIn('只读检查在线驱动', connection_hint(ready=False, has_candidates=False))
        for word in ('稳定回退', '连接所选设备', '手机', '授权', '扫码'):
            self.assertIn(word, connection_hint(ready=True, has_candidates=True))

    @patch('ce_connection_v3.aoa.metadata._collect', side_effect=AssertionError)
    def test_global_only(self, collect):
        for rows, expected in (
            ([OEM], 'MTP'), ([dict(OEM, service='WINUSB')], 'WinUSB'),
            ([AOA], '已有 Android 配件'), ([OEM, OEM], '同 ID'),
            ([dict(AOA, problem=28, service=None, inf=None)], '缺驱动'),
            ([dict(OEM, problem=5)], '未知'), ([], '未知'),
            ([dict(instance='OTHER')], '未发现'),
        ):
            text = connection_hint(ready=True, has_candidates=True, summary=summarize_drivers(rows))
            self.assertIn(expected, text)
            if expected in ('同 ID', '缺驱动', '已有 Android 配件'):
                self.assertNotIn('连接所选设备', text)
            self.assertIn('不代表所选设备', text)
            self.assertNotIn('PRIVATE', text)
        collect.assert_not_called()

    def test_unrecognized_input_is_not_echoed(self):
        _, absent = summarize_drivers([OEM])
        text = connection_hint(ready=False, has_candidates=True,
                               summary=('22d9:2764 · 原生 MTP PRIVATE', absent))
        self.assertIn('未知', text)
        self.assertNotIn('MTP', text)
        self.assertNotIn('PRIVATE', text)
