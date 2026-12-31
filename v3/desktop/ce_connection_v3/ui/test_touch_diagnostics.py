"""Offline diagnostics only. No device discovery, input or user logs."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from .window import AoaWindow
from .monitor import safe_fields
from ..aoa.touch_diagnostics import PHONE_LIMITS, TOUCH_COUNTERS


spec = importlib.util.spec_from_file_location(
    "hid_summary", Path(__file__).resolve().parents[3]/"tools"/"hid_summary.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


class TouchDiagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.start = dict.fromkeys(TOUCH_COUNTERS, 1)
        self.start.update(touch_v=1)
        phone = dict.fromkeys(PHONE_LIMITS, 0)
        phone.update(v=1, manual=1, max_bp=-1, screen=4, down=1, move=2, up=1,
                     span_x=32767, drag=1)
        self.end = dict(self.start, touch_diag=phone, touch_diag_pair=1,
                        touch_move_queued=5, touch_move_merged=3, touch_move_sent=3)

    def test_independent_event_without_verdict(self):
        v = AoaWindow()
        v.timer.stop()
        v.keepalive.stop()
        v.monitor = Mock()
        try:
            for kind, data in (("touch_diag_start", self.start), ("touch_diag", self.end)):
                v.handle_event(SimpleNamespace(kind=kind, metadata=data))
                v.monitor.record.assert_called_with(kind, data)
            self.assertEqual(v.monitor.record.call_count, 2)
            text = v.logs.toPlainText()
            self.assertIn("最大偏差 未测", text)
            self.assertIn("USB 成功 0 / 2 / 0", text)
            self.assertIn("轴跨度 X / Y 32767 / 未测", text)
            self.assertFalse(v.control_allowed)
        finally:
            v.monitor = None
            v.close_ready = True
            v.close()

    def test_scope_and_missing_values(self):
        old = dict(kind="stopped",t_ms=10,run_ms=10)
        stop = dict(kind="stopped",t_ms=110,run_ms=90,touch_move_queued=8,touch_move_merged=3)
        start = dict(kind="touch_diag_start",t_ms=40,**safe_fields(self.start))
        end = dict(kind="touch_diag",t_ms=90,**safe_fields(self.end))
        auto = dict(end,t_ms=95,touch_diag_pair=0,
                    touch_diag=dict(end["touch_diag"],manual=0,max_bp=100))
        output = report.comparison(map(json.dumps,[old,start,end,auto,stop]))
        for expected in ("电脑整轮 合并后移动 | 未测 | 5", "电脑末次手动区间 合并后移动 | 未测 | 2",
                         "手机末次自动 最大偏差 | 未测 | 1.00%", "手机末次手动 最大偏差 | 未测 | 未测",
                         "手机末次手动 拖动 / 长按 | 未测 / 未测 | 1 / 0"):
            self.assertIn(expected,output)
        end["touch_diag_pair"] = 0
        self.assertIn("电脑末次手动区间 合并后移动 | 未测",report.comparison(map(json.dumps,[start,end,stop])))
