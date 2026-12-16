import unittest
from unittest.mock import MagicMock, patch
import usb_network_probe as p

HOST = "192.168.42.2"
PEER = "192.168.42.1"
DATA = dict(index=8, route=8, nextHop="0.0.0.0", up=True, strong=True,
            pnp=r"USB\VID_22D9", description="Remote NDIS Compatible Device",
            addresses=[HOST + "/24"], gateways=[PEER])


class ProbeTests(unittest.TestCase):
    def test_adapter(self):
        self.assertEqual(p.verify(8, HOST, DATA), PEER)
        for change in (dict(index=7), dict(route=9), dict(strong=False), dict(up=False),
                       dict(description="Ethernet"), dict(pnp="PCI"), dict(gateways=[]),
                       dict(gateways=[PEER, PEER]), dict(gateways=["192.168.43.1"]),
                       dict(nextHop=PEER), dict(addresses=["192.168.42.3/24"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p.verify(8, HOST, DATA | change)

    @patch("builtins.print")
    @patch.object(p, "snapshot", return_value=DATA)
    @patch.object(p.socket, "SO_EXCLUSIVEADDRUSE", 1, create=True)
    @patch.object(p.socket, "socket")
    def test_only_gateway_root_get(self, factory, snapshot, output):
        server = factory.return_value.__enter__.return_value
        other, post, path, good = [MagicMock() for _ in range(4)]
        server.accept.side_effect = [(other, ("192.168.42.3", 1))] + [
            (conn, (PEER, 1)) for conn in (post, path, good)]
        post.recv.return_value = b"POST / HTTP/1.1\r\n\r\n"
        path.recv.return_value = b"GET /x HTTP/1.1\r\n\r\n"
        good.recv.side_effect = [b"GET / ", b"HTTP/1.1\r\n\r\n"]
        p.probe(8, HOST, 0)
        server.bind.assert_called_once_with((HOST, 0))
        other.recv.assert_not_called()
        for conn in (other, post, path):
            conn.sendall.assert_not_called()
        self.assertEqual(snapshot.call_count, 2)
        self.assertEqual(good.sendall.call_args.args[0].split(b"\r\n\r\n")[1], b"CE v3 USB OK")

    def test_timeout(self):
        with self.assertRaises(TimeoutError):
            p.remaining(0)
