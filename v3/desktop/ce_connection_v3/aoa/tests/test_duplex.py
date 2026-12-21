import threading
import time
import unittest
from types import SimpleNamespace

from ce_connection_v3.aoa.tls import CipherReader
from ce_connection_v3.protocol.wire import NetworkError


class Duplex(unittest.TestCase):
    def test_recv_flush_failure_poison(self):
        from unittest.mock import Mock
        from ce_connection_v3.aoa.tls import BioTLS
        bulk = Mock()
        bulk.write.side_effect = NetworkError('usb_timeout')
        stream = BioTLS(Mock(), bulk)
        stream.outgoing.write(b'x' * 17000)
        with self.assertRaisesRegex(NetworkError, 'usb_timeout'):
            stream.recv(1)
        with self.assertRaises(NetworkError):
            stream.sendall(b'error')
        with self.assertRaises(NetworkError):
            stream._flush(time.monotonic()+1)
        bulk.write.assert_called_once()
        stream.ssl.write.assert_not_called()


    def test_owner_stalled_and_recovery(self):
        for _ in range(20):
            calls = []
            full = threading.Event()
            def read(timeout):
                calls.append(len(calls))
                if len(calls) == 16:
                    full.set()
                return bytes([calls[-1]]) * 16384
            reader = CipherReader(SimpleNamespace(read=read), 0)
            try:
                self.assertTrue(full.wait(2))
                for i in range(128):
                    self.assertEqual(reader.take(time.monotonic()+1)[0], i)
                    self.assertLessEqual(len(calls), i+16)
                    self.assertLessEqual(reader.snapshot()['cipher_peak_bytes'], 262144)
                    reader.sync(0)
            finally:
                reader.close()
            self.assertFalse(reader.thread.is_alive())

    def test_read_blocked_and_failure_order(self):
        started, resume = threading.Event(), threading.Event()
        def read(timeout):
            if started.is_set():
                raise NetworkError('usb_disconnected')
            started.set()
            resume.wait(1)
            return b'abc'
        reader = CipherReader(SimpleNamespace(read=read), 12)
        self.addCleanup(reader.close)
        self.assertTrue(started.wait(1))
        with self.assertRaises(TimeoutError):
            reader.take(time.monotonic()+.01)
        self.assertFalse(resume.is_set())
        resume.set()
        self.assertEqual(reader.take(time.monotonic()+1), b'abc')
        with self.assertRaisesRegex(NetworkError, 'usb_disconnected'):
            reader.take(time.monotonic()+1)

    def test_tiny_chunks(self):
        reader = CipherReader(SimpleNamespace(read=lambda timeout:b'x'), 0)
        self.addCleanup(reader.close)
        with reader.cv:
            self.assertTrue(reader.cv.wait_for(lambda: len(reader.queue) == 64, 1))
            self.assertEqual(reader.used, 64)
