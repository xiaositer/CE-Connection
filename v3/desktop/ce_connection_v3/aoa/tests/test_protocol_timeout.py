"""Deterministic protocol clock, temporary private test identity, no devices or listeners."""
from pathlib import Path
from types import SimpleNamespace
import socket
import unittest
from unittest.mock import patch

from ce_connection_v3.aoa.session import AoaSession, SessionOptions
from ce_connection_v3.aoa.usb import DeviceSelector
from ce_connection_v3.protocol.wire import NetworkError, encode


class ProtocolTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.enterContext(patch('ce_connection_v3.aoa.session.time',monotonic=lambda:self.now))
        self.session = s = AoaSession(SessionOptions(Path('unused'),Path('unused'),DeviceSelector(1,2,1,(1,))))
        s._bulk = SimpleNamespace(protocol_version=2)
        s._socket = self
        s._channel_id = s._server_id = instance = '00000000-0000-4000-8000-000000000003'
        self.hello = encode(1,0,dict(versions=['3.0-AOA-M1'],codecs=['h264_annexb'],audio=False,
            control_capabilities=[],channel_id=instance,app_instance_id=instance,app_version='fixture'))
        self.auth = encode(3,1,dict(app_instance_id=instance,token=s._tokens.issue().token))
        self.sent = []

    def settimeout(self, seconds):
        self.interval = seconds

    def sendall(self, packet):
        self.sent.append(packet[5])

    def recv(self, size):
        if not self.events or self.events[0][0] > self.now + self.interval:
            self.now = round(self.now + self.interval, 5)
            raise socket.timeout()
        self.now, data = self.events.pop(0)
        return data() if callable(data) else data

    def run_until_timeout(self, *events):
        self.events = list(events)
        with self.assertRaisesRegex(NetworkError,'^timeout$'):
            self.session._serve('usb')
        return self.session._diagnostics()

    def test_auth_header_has_own_budget_after_slow_hello_body(self):
        self.events = [(0,self.hello[:24]),(4,self.hello[24:]),(6,self.auth),(6.1,b'')]
        self.session._serve('usb')
        self.assertEqual(self.sent[:2],[2,4])

    def test_partial_next_header_does_not_inherit_hello_body_clock(self):
        self.events = [(0,self.hello[:24]),(4,self.hello[24:]+self.auth[:2]),(6,self.auth[2:]),(6.1,b'')]
        self.session._serve('usb')
        self.assertEqual(self.sent[:2],[2,4])

    def test_first_header_and_body_stalls(self):
        for packet,stage in ((b'','header'),(self.hello[:4],'header'),(self.hello[:24],'body')):
            self.now = 0
            self.session._reset_diagnostics()
            d = self.run_until_timeout(*([(0,packet)] if packet else []))
            self.assertEqual((d['phase'],d['read_stage'],d['failure_point']),('hello',stage,'read_deadline'))
            self.assertEqual((self.now,d['rx_plain_bytes'],d['rx_messages']),(5,len(packet),0))
            self.assertGreater(d['rx_polls_expired'],0)

    def test_auth_total_not_extended_by_late_body(self):
        d=self.run_until_timeout((4,self.hello[:24]),(8,self.hello[24:]),(9,self.auth[:24]))
        self.assertEqual((self.now,d['phase'],d['failure_point']),(10,'auth','auth_deadline'))

    def test_pong_and_ping_restart_idle_without_video(self):
        def heartbeat(kind,seq):
            return encode(kind,seq,dict(session_id=self.session._peer.session_id,ping_id=0))
        d=self.run_until_timeout((0,self.hello),(0,self.auth),(2.2,lambda:heartbeat(11,2)),
                                 (4,lambda:heartbeat(10,3)))
        self.assertEqual((self.now,d['failure_point'],d['frames_received']),(10,'inbound_idle',0))
        self.assertEqual((d['rx_ping'],d['rx_pong'],d['tx_pong']),(1,1,1))
        self.assertEqual((d['rx_messages'],d['tx_messages']),(4,len(self.sent)))

    def test_real_memory_bio_fragmented_hello_and_reply(self):
        import ssl
        from tempfile import TemporaryDirectory
        from ce_connection_v3.aoa.tls import BioTLS
        from ce_connection_v3.protocol.certificates import ensure_identity
        from ce_connection_v3.protocol.identity import prepare_context
        from ce_connection_v3.protocol.security import verify_certificate_pin

        with TemporaryDirectory() as tmp:
            cert,key,_ = ensure_identity(Path(tmp)/'test-only')
            context,pin,_ = prepare_context(cert,key)
            client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            client.load_verify_locations(cafile=str(cert))
            incoming,outgoing = ssl.MemoryBIO(),ssl.MemoryBIO()
            peer = client.wrap_bio(incoming,outgoing,server_hostname='CE-Connection')
            def advance():
                try:
                    peer.do_handshake()
                except ssl.SSLWantReadError:
                    pass
            def read(timeout):
                advance()
                if not outgoing.pending:
                    raise socket.timeout()
                return outgoing.read(37)
            def write(data, deadline):
                incoming.write(data)
            server = BioTLS(context,SimpleNamespace(read=read,write=write))
            server.incoming.write(read(.1))
            server.do_handshake()
            advance()
            self.assertTrue(verify_certificate_pin(peer.getpeercert(binary_form=True),pin))
            peer.write(self.hello[:24])
            peer.write(self.hello[24:])
            self.assertEqual(server.recv(65536),self.hello[:24])
            self.assertEqual(server.recv(65536),self.hello[24:])
            reply = encode(2,0,dict(version='3.0-AOA-M1'))
            server.settimeout(2)
            server.sendall(reply)
            self.assertEqual(peer.read(65536),reply)
