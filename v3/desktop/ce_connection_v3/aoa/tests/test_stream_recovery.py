"""Offline scheduling tests. No USB backend, codec or wall-clock waits."""
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from ce_connection_v3.aoa.session import AoaSession, SessionOptions
from ce_connection_v3.aoa.usb import BulkTransport, DeviceSelector, IoStats
from ce_connection_v3.protocol.wire import NetworkError


class VideoRecovery(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.enterContext(patch('ce_connection_v3.aoa.session.time', monotonic=lambda: self.now))
        self.s = s = AoaSession(SessionOptions(Path('unused'), Path('unused'), DeviceSelector(1,2,1,(1,))))
        s._config = object()
        s._granted = True
        s._generation = 1
        s._pts = -1
        s._peer = SimpleNamespace(session_id='fixture')
        s._send = Mock()

    def frame(self, pts, idr=False):
        data = struct.pack('!QB', pts, int(idr)) + b'\0\0\1' + (b'\x65' if idr else b'\x41')
        self.s._video_frame(data, 1)

    def test_new_idr_supersedes_pending_gop(self):
        self.assertEqual(self.s.video_timing_snapshot(), (-1, -1, 0))
        self.frame(1, True)
        self.frame(2)
        self.frame(3, True)
        self.assertEqual(self.s.metrics_snapshot().queued_bytes, 4)
        snapshot = self.s.diagnostics_snapshot()
        self.assertEqual((snapshot['idr_bytes'], snapshot['drop_superseded']), (4, 2))
        self.now = .075
        self.assertEqual(self.s.take_video().presentation_time_us, 3)
        self.assertIsNone(self.s.take_video())
        self.assertEqual(self.s.video_timing_snapshot(), (75, -1, 2))
        self.s._send.assert_not_called()

    def test_full_queue_accepts_idr_and_wakes(self):
        self.frame(1,True)
        self.frame(2)
        self.frame(3)
        self.frame(4)
        self.frame(5)
        self.s.video_ready.clear()
        self.frame(6,True)
        self.assertTrue(self.s.video_ready.is_set())
        self.assertEqual(self.s.take_video().presentation_time_us,6)
        self.assertIsNone(self.s.take_video())
        self.assertEqual(self.s.metrics_snapshot().backpressure_events,0)
        self.s._send.assert_not_called()

    def test_buffered_idr_cancels_overflow_request(self):
        self.frame(1,True)
        self.frame(2)
        self.frame(3)
        self.frame(4)
        self.frame(5)
        self.s._buffered_bytes=48
        self.frame(6)
        self.assertEqual(self.s._keyframe_pending,'backpressure')
        self.assertIsNone(self.s.take_video())
        self.frame(7)
        self.assertIsNone(self.s.take_video())
        self.s._buffered_bytes=0
        self.frame(8,True)
        self.assertIsNone(self.s._keyframe_pending)
        self.assertTrue(self.s.take_video().is_idr)
        self.s._send.assert_not_called()

    def test_age_limit_on_dequeue_and_enqueue(self):
        self.frame(1, True)
        self.frame(2)
        self.now = .1
        self.assertIsNone(self.s.take_video())
        self.assertEqual(self.s._keyframe_pending,'backpressure')
        self.s._send.assert_not_called()
        self.frame(3,True)
        self.now = .201
        self.frame(4)
        self.assertIsNone(self.s.take_video())
        self.s._send.assert_called_once()
        metrics=self.s.diagnostics_snapshot()
        self.assertEqual((metrics['bp_age'],metrics['bp_stale']),(2,3))

    def test_byte_limit(self):
        self.frame(1,True)
        with self.s._lock:
            self.assertFalse(self.s._check_pressure(0,8*1024*1024-4))
            self.assertTrue(self.s._check_pressure(0,8*1024*1024-3))
        self.assertEqual(self.s.diagnostics_snapshot()['bp_bytes'],1)

    def overflow(self):
        for i in range(11):
            self.frame(i, i == 0)
        self.assertIsNone(self.s.take_video())
        self.assertEqual(self.s._send.call_count, 1)
        self.assertEqual(self.s.metrics_snapshot().backpressure_events, 1)
        self.assertEqual(self.s.metrics_snapshot().frames_accepted, 5)
        snapshot = self.s.diagnostics_snapshot()
        self.assertEqual((snapshot['drop_overflow'], snapshot['drop_wait_idr'],snapshot['bp_frames']), (5, 6, 1))

    def test_recovery_does_not_extend_deadline(self):
        self.overflow()
        self.now = 1
        self.s._request_keyframe('backpressure')
        self.assertEqual(self.s._idr_deadline, 2)
        self.now = 1.25
        self.frame(11, True)
        self.assertIsNone(self.s._idr_deadline)
        self.assertTrue(self.s.take_video().is_idr)
        self.assertEqual(self.s.video_timing_snapshot(), (0, 1250, 5))

    def test_late_idr_cannot_reset_timeout(self):
        self.overflow()
        self.now = 2
        with self.assertRaisesRegex(NetworkError, 'timeout'):
            self.frame(11, True)
        self.assertEqual(self.s._failure_point, 'idr_deadline')

    def test_rate_limited_request_cancelled_by_spontaneous_idr(self):
        self.s._request_keyframe('startup')
        self.frame(1, True)
        for i in range(2,7):
            self.frame(i)
        self.assertIsNone(self.s._idr_deadline)
        self.assertEqual(self.s._keyframe_pending, 'backpressure')
        self.frame(7, True)
        self.assertIsNone(self.s._keyframe_pending)
        self.assertEqual(self.s._send.call_count, 1)


class WriteBudget(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.enterContext(patch('ce_connection_v3.aoa.usb.time', monotonic=lambda: self.now,
                                monotonic_ns=lambda: int(self.now * 1e9)))
        self.b = b = BulkTransport.__new__(BulkTransport)
        b.writes = IoStats()
        b.core = SimpleNamespace(USBTimeoutError=TimeoutError, USBError=OSError)
        b.cancel = SimpleNamespace(is_set=lambda: False)
        b.ep_out = 1
        b.device = Mock()

    def test_short_write_advances_and_shares_budget(self):
        def write(ep, data, timeout):
            self.now += .25
            return min(2, len(data))
        self.b.device.write.side_effect = write
        self.b.write(b'abc', 5)
        self.assertEqual(self.b.writes.snapshot(''), dict(status='ok', last_us=500000,
                         peak_us=500000, busy_ms=0, ok_age_ms=0))
        self.assertEqual([(c.args[1], c.kwargs['timeout']) for c in self.b.device.write.call_args_list],
                         [(b'abc', 2000), (b'c', 1750)])

    def test_unknown_progress_never_replays(self):
        self.b.device.write.side_effect = TimeoutError
        with self.assertRaisesRegex(NetworkError, 'usb_timeout'):
            self.b.write(bytes(20000), 1)
        self.b.device.write.assert_called_once_with(1, bytes(16384), timeout=1000)

    def test_no_unbounded_or_late_writes(self):
        with self.assertRaisesRegex(NetworkError, 'usb_timeout'):
            self.b.write(b'abc', .0005)
        self.b.device.write.assert_not_called()
        def late(*args, **kwargs):
            self.now = 2
            return 3
        self.b.device.write.side_effect = late
        with self.assertRaisesRegex(NetworkError, 'usb_timeout'):
            self.b.write(b'abc', 2)
        self.assertEqual(self.b.device.write.call_count, 1)
