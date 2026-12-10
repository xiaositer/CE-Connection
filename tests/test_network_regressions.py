from pathlib import Path
import os
import socket
import ssl
import subprocess
import tempfile
import time
import unittest

from ce_connection.network import ListenOptions, NetworkSession, ensure_identity
from ce_connection.network.wire import decode_json, NetworkError


class FiniteJsonTests(unittest.TestCase):
    def test_overflow_in_unknown_nested_fields_rejected(self):
        for payload in (b'{"unknown":1e999}', b'{"a":[{"unknown":-1e999}]}',
                        b'{"a":{"b":[1e10000]}}'):
            with self.subTest(payload=payload), self.assertRaises(NetworkError):
                decode_json(payload)
        self.assertEqual(decode_json(b'{"unknown":1e100}'), {'unknown': 1e100})


class IdentityPermissionTests(unittest.TestCase):
    def setUp(self):
        Path('.runtime').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir='.runtime')
        self.directory = Path(self.temp.name)/'identity'

    def tearDown(self):
        self.temp.cleanup()

    @unittest.skipUnless(os.name == 'nt', 'Windows ACL regression')
    def test_existing_everyone_directory_rejected_without_acl_mutation(self):
        self.directory.mkdir()
        subprocess.run(['icacls', str(self.directory), '/grant', '*S-1-1-0:(OI)(CI)R'],
                       check=True, capture_output=True)
        before = subprocess.check_output(['icacls', str(self.directory)])
        with self.assertRaises(ValueError):
            ensure_identity(self.directory)
        self.assertEqual(before, subprocess.check_output(['icacls', str(self.directory)]))
        self.assertFalse((self.directory/'private.key').exists())

    @unittest.skipUnless(os.name == 'nt', 'Windows ACL regression')
    def test_existing_file_acl_rejected_by_generation_and_listener(self):
        cert,key,_ = ensure_identity(self.directory)
        subprocess.run(['icacls', str(key), '/grant', '*S-1-1-0:R'], check=True, capture_output=True)
        before = subprocess.check_output(['icacls', str(key)])
        with self.assertRaises(ValueError):
            ensure_identity(self.directory)
        session = NetworkSession(ListenOptions('127.0.0.1',cert,key,0))
        try:
            with self.assertRaises(ValueError):
                session.start_listening()
            self.assertIsNone(session._thread)
        finally:
            session.close()
        self.assertEqual(before, subprocess.check_output(['icacls', str(key)]))

    def test_new_identity_and_existing_safe_files_accepted(self):
        identity = ensure_identity(self.directory)
        self.assertEqual(ensure_identity(self.directory), identity)


class HandshakeCloseTests(unittest.TestCase):
    def test_immediate_close_and_failed_handshake_leave_no_worker(self):
        Path('.runtime').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='.runtime') as temporary:
            cert,key,_ = ensure_identity(Path(temporary)/'identity')
            for malformed in (False,True):
                session=NetworkSession(ListenOptions('127.0.0.1',cert,key,0))
                info=session.start_listening()
                raw=socket.create_connection((info.address,info.port),timeout=2)
                try:
                    if malformed:
                        raw.sendall(b'not a TLS client hello\r\n')
                        raw.shutdown(socket.SHUT_WR)
                        deadline=time.monotonic()+2
                        while time.monotonic()<deadline:
                            if any(e.kind=='stopped' for e in session.drain_events()):
                                break
                            time.sleep(.01)
                    session.close()
                    self.assertFalse(session._thread.is_alive())
                    self.assertEqual(session.state,'stopped')
                finally:
                    raw.close()
                    session.close()

    def test_close_interrupts_real_half_handshake_without_client_close(self):
        Path('.runtime').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='.runtime') as temporary:
            cert,key,_ = ensure_identity(Path(temporary)/'identity')
            for attempt in range(3):
                session = NetworkSession(ListenOptions('127.0.0.1',cert,key,0))
                info = session.start_listening()
                raw = socket.create_connection((info.address,info.port),timeout=2)
                try:
                    deadline = time.monotonic()+2
                    while not isinstance(session._socket,ssl.SSLSocket) and time.monotonic()<deadline:
                        time.sleep(.01)
                    self.assertIsInstance(session._socket,ssl.SSLSocket)
                    started=time.monotonic()
                    session.close()
                    self.assertLess(time.monotonic()-started,2.5)
                    self.assertFalse(session._thread.is_alive())
                    self.assertEqual(session.state,'stopped')
                finally:
                    raw.close()
                    session.close()
