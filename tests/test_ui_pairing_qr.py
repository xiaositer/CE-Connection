"""All pairing inputs below are fixed fake values; no QR, token or image files."""
import os
import time
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from ce_connection.network import ListenOptions, PairingInfo, NetworkEvent
from ce_connection.network.pairing_qr import parse_pairing_payload
from ce_connection.ui.network_view import NetworkView
from ce_connection.ui.pairing_qr import qr_image


class FakeSession:
    state = 'listening'
    def __init__(self, options):
        self.options = options
        self.events = []
        self.issued = 0
    def start_listening(self):
        self.issued += 1
        return PairingInfo(self.options.bind_address,self.options.port,'a'*64,
                           ('B' if self.issued == 1 else 'C')*26,120)
    renew_pairing = start_listening
    def drain_events(self):
        result,self.events=self.events,[]
        return result
    def take_video(self): return None
    def close(self, timeout): pass


class QrUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def wait(self, condition):
        end=time.monotonic()+3
        while time.monotonic()<end:
            self.app.processEvents()
            if condition(): return
            time.sleep(.01)
        self.fail('UI timed out')
    def setUp(self):
        self.identity_threads=[]
        def identity(directory):
            self.identity_threads.append(threading.get_ident())
            return directory/'server.pem',directory/'private.key',directory/'server-id'
        self.view=NetworkView(NS(ListenOptions=ListenOptions,NetworkSession=FakeSession,ensure_identity=identity))
        self.view.local_addresses.add('192.168.42.100')
        self.view.address.setText('192.168.42.100')
    def tearDown(self):
        self.view.shutdown()
        self.wait(lambda:self.view.close_ready)
    def test_payload_qr_refresh_expiry_and_consumption(self):
        with patch('ce_connection.ui.network_view.qr_image', wraps=qr_image) as render:
            self.view.start_listening()
            self.wait(lambda:render.call_count==1)
            self.assertFalse(self.view.qr.pixmap().isNull())
            parsed=parse_pairing_payload(render.call_args.args[0])
            self.assertEqual((parsed.host,parsed.port,parsed.certificate_sha256,parsed.token),
                             ('192.168.42.100',27184,'a'*64,'B'*26))
            self.assertGreater(parsed.expires_at_unix_ms,int(time.time()*1000))
            self.assertTrue(self.view.advanced.isHidden())
            self.assertNotEqual(self.identity_threads[0],threading.get_ident())
            self.view.deadline=time.monotonic()-1
            self.view.tick()
            self.assertTrue(self.view.qr.pixmap().isNull())
            self.assertEqual(self.view.pairing.toPlainText(),'')
            self.assertIn('已过期',self.view.qr.text())
            self.view.renew_pairing()
            self.assertTrue(self.view.qr.pixmap().isNull())
            self.wait(lambda:render.call_count==2)
            self.assertEqual(parse_pairing_payload(render.call_args.args[0]).token,'C'*26)
            self.view.session.state='paired'
            self.view.session.events=[NetworkEvent('paired',None,{})]
            self.view.tick()
            self.assertTrue(self.view.qr.pixmap().isNull())
            self.assertEqual(self.view.pairing.toPlainText(),'')
            self.view.renew_pairing()
            self.assertIsNone(self.view.worker)
            self.assertEqual(render.call_count,2)
    def test_stop_clears_qr_and_secret(self):
        self.view.start_listening()
        self.wait(lambda:not self.view.qr.pixmap().isNull())
        self.view.stop_receiving()
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.pairing.toPlainText(),'')
        self.wait(lambda:self.view.session is None)
    def test_stop_during_refresh_does_not_redisplay_qr(self):
        self.view.start_listening()
        self.wait(lambda:not self.view.qr.pixmap().isNull())
        release=threading.Event()
        original=self.view.session.renew_pairing
        def delayed():
            release.wait(1)
            return original()
        self.view.session.renew_pairing=delayed
        self.view.renew_pairing()
        self.view.stop_receiving()
        release.set()
        self.wait(lambda:self.view.session is None)
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertEqual(self.view.pairing.toPlainText(),'')

    def test_identity_failure_fails_closed(self):
        def unsafe(directory): raise ValueError('fake-secret-must-not-appear')
        self.view.backend.ensure_identity=unsafe
        self.view.start_listening()
        self.wait(lambda:self.view.worker is None)
        self.assertIsNone(self.view.session)
        self.assertTrue(self.view.qr.pixmap().isNull())
        self.assertNotIn('fake-secret',self.view.status.text())
        self.assertIn('ACL',self.view.status.text())
    def test_image_in_memory_has_quiet_zone(self):
        image=qr_image('fixed fake QR encoder test')
        self.assertFalse(image.isNull())
        self.assertEqual(image.pixelColor(0,0).name(),'#ffffff')
        self.assertEqual(image.width(),image.height())
