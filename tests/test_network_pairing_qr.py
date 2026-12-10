import json
from pathlib import Path
import unittest

from ce_connection.network import PairingInfo
from ce_connection.network.pairing_qr import build_pairing_payload, parse_pairing_payload


class PairingQrTests(unittest.TestCase):
    def setUp(self):
        self.obj=json.loads(Path('docs/pairing-qr-v1-golden.json').read_text())

    def test_shared_golden_roundtrip_and_secret_repr(self):
        obj=self.obj
        info=PairingInfo(obj['host'],obj['port'],obj['certificate_sha256'],obj['token'])
        text=build_pairing_payload(info,expires_at_unix_ms=obj['expires_at_unix_ms'])
        self.assertEqual(json.loads(text),obj)
        result=parse_pairing_payload(text.encode())
        self.assertEqual(result.host,obj['host'])
        self.assertNotIn(obj['token'],repr(result))

    def test_local_expiry_is_only_hint(self):
        self.obj['expires_at_unix_ms']=1
        self.assertEqual(parse_pairing_payload(json.dumps(self.obj)).expires_at_unix_ms,1)

    def test_host_and_scheme_rejections(self):
        for host in ('localhost','https://192.168.42.100','ce://connect','127.0.0.1','0.0.0.0',
                     '8.8.8.8','224.0.0.1','192.168.042.1','192.168.42.1:27184','::1',' 192.168.42.1'):
            with self.subTest(host=host),self.assertRaises(ValueError):
                parse_pairing_payload(json.dumps(dict(self.obj,host=host)))
        for payload in ('ce://anything','https://example.com',b'\xff',b'\xef\xbb\xbf{}','x'*1025):
            with self.assertRaises(ValueError):
                parse_pairing_payload(payload)

    def test_schema_numeric_and_secret_formats(self):
        bad={'version':[True,1.0,2],'port':[True,1,65536,'27184'],
             'expires_at_unix_ms':[False,0,1.5,float('inf'),9007199254740992],
             'certificate_sha256':['a'*63,'A'*64,'a:'*32],
             'token':['a'*26,'A'*6,'A'*26+'=']}
        for key,values in bad.items():
            for value in values:
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    parse_pairing_payload(json.dumps(dict(self.obj,**{key:value})))
        for obj in (dict(self.obj,unknown=1),{k:v for k,v in self.obj.items() if k!='host'},[]):
            with self.assertRaises(ValueError):
                parse_pairing_payload(json.dumps(obj))

    def test_duplicate_fields_and_overflow_rejected_without_secret_error(self):
        payload=json.dumps(self.obj)[:-1]+',"token":"BBBBBBBBBBBBBBBBBBBBBBBBBB"}'
        with self.assertRaisesRegex(ValueError,'^Invalid pairing QR$'):
            parse_pairing_payload(payload)
        with self.assertRaises(ValueError):
            parse_pairing_payload(json.dumps(self.obj).replace(str(self.obj['expires_at_unix_ms']),'1e999'))
