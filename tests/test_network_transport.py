import base64
import json
from pathlib import Path
import socket
import ssl
import struct
import tempfile
import time
import unittest
import uuid
from dataclasses import FrozenInstanceError, fields
import threading

from ce_connection.network import ListenOptions, NetworkSession, ensure_identity
from ce_connection.network.security import verify_certificate_pin
from ce_connection.network.wire import HEADER, NetworkError, decode_json, encode, validate_header


class WireTests(unittest.TestCase):
    def test_published_golden_vectors(self):
        vectors=json.loads(Path('docs/protocol-v2-golden.json').read_text())['vectors']
        for vector in vectors:
            payload=bytes.fromhex(vector['payload_hex']) if 'payload_hex' in vector else vector['payload']
            packet=encode(vector.get('type',1),vector.get('sequence',0),payload,vector.get('generation',0))
            self.assertEqual(packet.hex(),vector['packet_hex'],vector['name'])

    def test_header_golden_and_limits(self):
        packet = encode(1, 0, {'a':1})
        self.assertEqual(packet.hex(), '4345563202010000000000000000000000000000000000077b2261223a317d')
        for head in [HEADER.pack(b'CEV2',2,8,0,1,0,4194305),
                     HEADER.pack(b'CEV2',2,1,0,0,1,10),
                     HEADER.pack(b'CEV2',2,1,1,0,0,10)]:
            with self.assertRaises(NetworkError):
                validate_header(head,0)

    def test_strict_json(self):
        for payload in [b'{"x":1,"x":2}', b'{"x":NaN}', b'[]', b'\xef\xbb\xbf{}', b'{"x":"'+b'a'*257+b'"}']:
            with self.assertRaises(NetworkError):
                decode_json(payload)


class TransportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path('.runtime')
        base.mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=base)
        cls.cert, cls.key, cls.identity = ensure_identity(Path(cls.temp.name)/'identity')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.server = NetworkSession(ListenOptions('127.0.0.1',self.cert,self.key,0))
        self.info = self.server.start_listening()
        self.seq = 0
        self.instance = str(uuid.uuid4())

    def tearDown(self):
        if hasattr(self,'client'):
            self.client.close()
        self.server.close()

    def connect(self):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Simulator deliberately uses explicit pin instead of CA trust.
        context.check_hostname=False
        context.verify_mode=ssl.CERT_NONE
        self.client=context.wrap_socket(socket.create_connection((self.info.address,self.info.port)),server_hostname='localhost')
        self.client.settimeout(3)
        self.assertTrue(verify_certificate_pin(self.client.getpeercert(binary_form=True),self.info.certificate_sha256))

    def send(self,kind,obj,generation=0):
        packet=encode(kind,self.seq,obj,generation)
        # Deliberately fragment envelope at non-field boundaries.
        self.client.sendall(packet[:3])
        self.client.sendall(packet[3:])
        self.seq+=1

    def receive(self):
        def exact(n):
            data=b''
            while len(data)<n:
                chunk=self.client.recv(n-len(data))
                if not chunk:
                    raise EOFError()
                data+=chunk
            return data
        header=HEADER.unpack(exact(24))
        body=exact(header[-1])
        return header[2],decode_json(body)

    def auth(self,token=None):
        self.connect()
        self.send(1,dict(versions=['2.0'],app_version='test',app_instance_id=self.instance,
                         codecs=['h264_annexb'],control_capabilities=[],audio=False))
        self.assertEqual(self.receive()[0],2)
        self.send(3,dict(token=token or self.info.token,app_instance_id=self.instance))
        kind,obj=self.receive()
        return kind,obj

    def wait_state(self,state):
        deadline=time.monotonic()+2
        while self.server.state!=state and time.monotonic()<deadline:
            time.sleep(.01)
        self.assertEqual(self.server.state,state)

    def test_auth_wrong_token_and_unauthenticated_media(self):
        self.assertEqual(self.auth('A'*26)[0],14)
        self.assertIsNone(self.server.take_video())

    def test_performance_request_supported_without_wire_change(self):
        self.auth()
        self.wait_state('paired')
        for values in [dict(max_size=1921),dict(max_fps=61),dict(bit_rate=20000001),
                       dict(max_size=True),dict(max_fps=0),dict(bit_rate=99999)]:
            with self.assertRaises(NetworkError):
                self.server.request_start(**values)
        self.server.request_start(max_size=1920,max_fps=60,bit_rate=8000000)
        kind,message = self.receive()
        self.assertEqual(kind,6)
        self.assertEqual((message['max_size'],message['max_fps'],message['bit_rate']),(1920,60,8000000))

    def test_metrics_snapshot_counters_recovery_and_epoch(self):
        from ce_connection.network import NetworkMetrics
        sid,_ = self.backpressure_request()
        snap = self.server.metrics_snapshot()
        self.assertIsInstance(snap,NetworkMetrics)
        self.assertEqual((snap.frames_received,snap.frames_accepted),(5,4))
        self.assertEqual((snap.video_bytes_received,snap.backpressure_events),(30,1))
        self.assertEqual((snap.idr_requests,snap.idr_received),(2,1))
        self.assertEqual((snap.queued_au,snap.queued_bytes,snap.waiting_idr),(0,0,1))
        self.assertTrue(all(type(getattr(snap,f.name)) is int and getattr(snap,f.name)>=0 for f in fields(snap)))
        with self.assertRaises(FrozenInstanceError):
            snap.frames_received = 0
        self.assertNotIn(self.info.token,repr(snap))
        self.assertNotIn(self.info.certificate_sha256,repr(snap))
        self.send(8,struct.pack('!QB',16475000000,1)+b'\0\0\0\1\x65\x01',1)
        until=time.monotonic()+1
        while self.server.metrics_snapshot().idr_received<2 and time.monotonic()<until:
            time.sleep(.01)
        after=self.server.metrics_snapshot()
        self.assertEqual((after.frames_received,after.frames_accepted,after.video_bytes_received),(6,5,36))
        self.assertEqual((after.idr_received,after.queued_au,after.queued_bytes,after.waiting_idr),(2,1,6,0))
        self.assertGreater(after.sampled_at_ns,snap.sampled_at_ns)
        self.server.take_video()
        self.assertEqual(self.server.metrics_snapshot().queued_bytes,0)
        self.client.close()
        self.wait_state('listening')
        self.info=self.server.renew_pairing()
        self.seq=0
        self.auth()
        fresh=self.server.metrics_snapshot()
        self.assertGreater(fresh.epoch,after.epoch)
        self.assertEqual((fresh.frames_received,fresh.frames_accepted,fresh.video_bytes_received,
                          fresh.backpressure_events,fresh.idr_requests,fresh.idr_received,fresh.generation),(0,0,0,0,0,0,0))

    def test_concurrent_metrics_are_bounded_and_do_not_produce_events(self):
        self.begin_static_stream()
        self.server.drain_events()
        observed=[]
        def sample():
            for _ in range(500):
                observed.append(self.server.metrics_snapshot())
        readers=[threading.Thread(target=sample) for _ in range(3)]
        for reader in readers:
            reader.start()
        # Consumer and snapshots share only the bounded queue lock.
        self.server.take_video()
        for reader in readers:
            reader.join(2)
            self.assertFalse(reader.is_alive())
        self.assertEqual(len(observed),1500)
        self.assertTrue(all(0<=s.queued_au<=3 and 0<=s.queued_bytes<=8*1024*1024 for s in observed))
        self.assertFalse(self.server.drain_events())

    def test_peer_codec_error_survives_final_stopped_event(self):
        self.auth()
        self.send(14,{'code':'codec','fatal':True})
        self.wait_state('listening')
        events=self.server.drain_events()
        error=next(e for e in events if e.kind=='error' and e.metadata.get('origin')=='peer')
        self.assertEqual(error.metadata['code'],'codec')
        self.assertEqual(error.metadata['failure_point'],'remote_error')
        self.assertEqual(error.metadata['configs'],0)
        self.assertEqual(error.metadata['frames_received'],0)
        stopped=next(e for e in events if e.kind=='stopped')
        self.assertEqual(stopped.metadata['reason'],'error')
        safe=repr([dict(e.metadata) for e in events])
        self.assertNotIn(self.info.token,safe)
        self.assertNotIn(self.info.certificate_sha256,safe)

    def test_peer_stop_reason_is_not_replaced_by_network(self):
        _,obj=self.auth()
        self.send(12,dict(session_id=obj['session_id'],reason='locked'))
        self.assertEqual(self.receive()[0],13)
        self.wait_state('listening')
        events=self.server.drain_events()
        stopped=next(e for e in events if e.kind=='stopped')
        self.assertEqual(stopped.metadata['reason'],'locked')
        self.assertEqual(stopped.metadata['phase'],'remote_stop')

    def test_idr_timeout_reports_specific_deadline_with_same_two_seconds(self):
        _,obj=self.auth()
        sid=obj['session_id']
        self.wait_state('paired')
        self.server.request_start()
        self.assertEqual(self.receive()[0],6)
        self.send(5,dict(session_id=sid,state='starting',projection_granted=True,
                         accessibility_enabled=False,user_control_enabled=False,control_capabilities=[],reason='none'))
        self.send(7,dict(session_id=sid,codec='h264_annexb',width=1280,height=720,
                         display_width=1280,display_height=720,rotation=0,
                         content_rect=dict(x=0,y=0,width=1280,height=720),
                         csd_base64=base64.b64encode(b'\0\0\0\1\x67\x01\0\0\0\1\x68\x01').decode(),timebase='microseconds'),1)
        self.assertEqual(self.receive()[0],9)
        deadline=time.monotonic()+3.5
        collected=[]
        while time.monotonic()<deadline:
            collected.extend(self.server.drain_events())
            if any(e.kind=='stopped' for e in collected):
                break
            time.sleep(.01)
        error=next(e for e in collected if e.kind=='error')
        self.assertEqual(error.metadata['code'],'timeout')
        self.assertEqual(error.metadata['failure_point'],'idr_deadline')
        self.assertEqual(error.metadata['configs'],1)
        self.assertEqual(error.metadata['frames_received'],0)

    def test_one_frame_then_static_with_tls_heartbeats_stays_streaming(self):
        sid=self.begin_static_stream()
        pongs=0
        deadline=time.monotonic()+7
        while time.monotonic()<deadline:
            kind,message=self.receive()
            self.assertEqual(kind,10)
            self.assertIs(type(message['ping_id']),int)
            self.assertLessEqual(message['ping_id'],0xffffffff)
            self.send(11,dict(session_id=sid,ping_id=message['ping_id']))
            pongs+=1
        self.assertGreaterEqual(pongs,3)
        self.assertEqual(self.server.state,'streaming')
        self.assertGreaterEqual(self.server._diagnostics()['rx_pong'],3)
        self.assertGreaterEqual(self.server._diagnostics()['tx_ping'],3)
        self.assertIsNone(self.server._idr_deadline)
        self.assertFalse(any(e.kind=='error' for e in self.server.drain_events()))
        self.send(12,dict(session_id=sid,reason='user'))
        self.assertEqual(self.receive()[0],13)

    def begin_static_stream(self):
        _,obj=self.auth()
        sid=obj['session_id']
        self.wait_state('paired')
        self.server.request_start()
        self.assertEqual(self.receive()[0],6)
        self.send(5,dict(session_id=sid,state='starting',projection_granted=True,
                         accessibility_enabled=False,user_control_enabled=False,control_capabilities=[],reason='none'))
        self.send(7,dict(session_id=sid,codec='h264_annexb',width=1280,height=720,
                         display_width=1280,display_height=720,rotation=0,
                         content_rect=dict(x=0,y=0,width=1280,height=720),
                         csd_base64=base64.b64encode(b'\0\0\0\1\x67\x01\0\0\0\1\x68\x01').decode(),timebase='microseconds'),1)
        self.assertEqual(self.receive()[0],9)
        self.send(8,struct.pack('!QB',16474064798,1)+b'\0\0\0\1\x65\x01',1)
        self.wait_state('streaming')
        self.assertIsNotNone(self.server.take_video())
        return sid

    def test_ping_zero_one_are_echoed_without_coercion_on_real_tls(self):
        _,obj=self.auth()
        for ping in (0,1):
            self.send(10,dict(session_id=obj['session_id'],ping_id=ping))
            kind,message=self.receive()
            self.assertEqual(kind,11)
            self.assertIs(type(message['ping_id']),int)
            self.assertEqual(message['ping_id'],ping)

    def backpressure_request(self):
        sid = self.begin_static_stream()
        for pts in range(16474064800,16474064804):
            self.send(8,struct.pack('!QB',pts,0)+b'\0\0\0\1\x41\x01',1)
        # No consumer: the fourth dependent AU overflows the three-AU queue.
        while True:
            kind,message = self.receive()
            if kind == 10:
                self.send(11,dict(session_id=sid,ping_id=message['ping_id']))
            elif kind == 9:
                self.assertEqual(message['reason'],'backpressure')
                self.assertIsNone(self.server.take_video())
                return sid,time.monotonic()
            else:
                self.fail(f'unexpected control type {kind}')

    def recovery_traffic(self,sid,duration):
        started = time.monotonic()
        until = started+duration
        self.client.settimeout(.1)
        requests = []
        pts = 16474064900
        while time.monotonic() < until:
            # Stop producing before the expected close so unread test data cannot
            # cause TLS teardown to race receipt of the server's ERROR packet.
            if time.monotonic()-started < 1.5:
                self.send(8,struct.pack('!QB',pts,0)+b'\0\0\0\1\x41\x01',1)
                pts += 1
                self.send(10,dict(session_id=sid,ping_id=1))
            try:
                kind,message = self.receive()
            except socket.timeout:
                continue
            if kind == 10:
                self.send(11,dict(session_id=sid,ping_id=message['ping_id']))
            elif kind == 9:
                requests.append(time.monotonic())
            elif kind == 14:
                return message,requests
            time.sleep(.01)
        return None,requests

    def test_suppressed_backpressure_request_gets_full_response_window(self):
        sid,sent_at = self.backpressure_request()
        error,_ = self.recovery_traffic(sid,1.5)
        self.assertIsNone(error,'IDR deadline expired before two seconds after actual request')
        self.send(8,struct.pack('!QB',16475000000,1)+b'\0\0\0\1\x65\x01',1)
        deadline = time.monotonic()+1
        frame = None
        while frame is None and time.monotonic()<deadline:
            frame = self.server.take_video()
            time.sleep(.01)
        self.assertIsNotNone(frame)
        self.assertTrue(frame.is_idr)
        self.assertLess(time.monotonic()-sent_at,2.0)
        self.assertIsNone(self.server._idr_deadline)
        self.assertIsNone(self.server._keyframe_pending)

    def test_recovery_retries_and_legal_traffic_do_not_extend_deadline(self):
        sid,sent_at = self.backpressure_request()
        error,retries = self.recovery_traffic(sid,3)
        elapsed = time.monotonic()-sent_at
        self.assertEqual(error,{'code':'timeout','fatal':True})
        self.assertGreaterEqual(elapsed,1.85)
        self.assertLess(elapsed,2.7)
        self.assertTrue(retries)
        self.assertGreaterEqual(retries[0]-sent_at,.9)
        for first,second in zip(retries,retries[1:]):
            self.assertGreaterEqual(second-first,.9)
        self.wait_state('listening')
        error_event = next(e for e in self.server.drain_events() if e.kind=='error')
        self.assertEqual(error_event.metadata['failure_point'],'idr_deadline')
        self.assertEqual(error_event.metadata['configs'],1)
        self.assertGreater(error_event.metadata['frames_received'],4)
        self.assertGreater(error_event.metadata['rx_ping'],0)
        self.assertEqual(error_event.metadata['frames_accepted'],4)

    def test_idr_before_deferred_request_cancels_pending_recovery(self):
        sid = self.begin_static_stream()
        for pts in range(16474064800,16474064804):
            self.send(8,struct.pack('!QB',pts,0)+b'\0\0\0\1\x41\x01',1)
        # PING/PONG is a barrier after the fourth AU has been handled.
        self.send(10,dict(session_id=sid,ping_id=42))
        self.assertEqual(self.receive()[0],11)
        self.assertEqual(self.server._keyframe_pending,'backpressure')
        self.assertIsNone(self.server._idr_deadline)
        self.send(8,struct.pack('!QB',16475000000,1)+b'\0\0\0\1\x65\x01',1)
        self.send(10,dict(session_id=sid,ping_id=43))
        self.assertEqual(self.receive()[0],11)
        self.assertTrue(self.server.take_video().is_idr)
        self.assertIsNone(self.server._keyframe_pending)
        self.assertIsNone(self.server._idr_deadline)
        # Cross the prior request's one-second throttle boundary without media.
        time.sleep(1.05)
        self.send(10,dict(session_id=sid,ping_id=44))
        kind,message = self.receive()
        if kind == 10:
            self.send(11,dict(session_id=sid,ping_id=message['ping_id']))
            kind,message = self.receive()
        self.assertEqual((kind,message['ping_id']),(11,44))
        self.assertIsNone(self.server._keyframe_pending)

    def test_one_frame_without_peer_heartbeats_is_inbound_idle_not_idr(self):
        self.begin_static_stream()
        events=[]
        deadline=time.monotonic()+7
        while time.monotonic()<deadline:
            events.extend(self.server.drain_events())
            if any(e.kind=='stopped' for e in events):
                break
            time.sleep(.01)
        error=next(e for e in events if e.kind=='error')
        self.assertEqual(error.metadata['code'],'timeout')
        self.assertEqual(error.metadata['failure_point'],'inbound_idle')
        self.assertEqual(error.metadata['frames_accepted'],1)
        self.assertEqual(error.metadata['rx_pong'],0)
        self.assertGreaterEqual(error.metadata['tx_ping'],2)
        self.assertIsNone(self.server._idr_deadline)

    def test_peer_cannot_enable_control(self):
        kind,obj=self.auth()
        self.assertEqual(kind,4)
        self.assertEqual(obj['control_capabilities'],[])
        self.send(15,{'session_id':obj['session_id']},1)
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            events=self.server.drain_events()
            if any(e.kind=='stopped' for e in events):
                break
            time.sleep(.01)
        self.assertIsNone(self.server.take_video())

    def test_media_before_authentication_is_rejected(self):
        self.connect()
        self.send(8,struct.pack('!QB',0,1)+b'\0\0\0\1\x65\x01',1)
        self.assertEqual(self.receive(),(14,{'code':'bad_state','fatal':True}))
        self.assertIsNone(self.server.take_video())

    def test_wrong_pin_comparison_rejects_before_token(self):
        self.connect()
        self.assertFalse(verify_certificate_pin(self.client.getpeercert(binary_form=True),'0'*64))
        self.assertEqual(self.seq,0)

    def test_authenticated_video_and_stop(self):
        _,obj=self.auth()
        sid=obj['session_id']
        self.wait_state('paired')
        self.server.request_start()
        self.assertEqual(self.receive()[0],6)
        self.send(5,dict(session_id=sid,state='starting',projection_granted=True,
                         accessibility_enabled=False,user_control_enabled=False,control_capabilities=[],reason='none'))
        self.send(7,dict(session_id=sid,codec='h264_annexb',width=1280,height=720,
                         display_width=1280,display_height=720,rotation=0,
                         content_rect=dict(x=0,y=0,width=1280,height=720),
                         csd_base64=base64.b64encode(b'\0\0\0\1\x67\x01\0\0\0\1\x68\x01').decode(),timebase='microseconds'),1)
        self.assertEqual(self.receive()[0],9)
        self.send(8,struct.pack('!QB',0,1)+b'\0\0\0\1\x65\x01',1)
        self.wait_state('streaming')
        frame=self.server.take_video()
        self.assertTrue(frame.is_idr)
        self.assertEqual(frame.config.content_rect,(0,0,1280,720))
        self.server.request_stop()
        self.assertEqual(self.receive()[0],12)
        self.send(13,dict(session_id=sid,reason='user',resources_released=True))
        self.wait_state('listening')
        self.assertIsNone(self.server.take_video())

    def test_identity_persists_and_pairing_repr_hides_token(self):
        self.assertEqual(ensure_identity(self.cert.parent),(self.cert,self.key,self.identity))
        self.assertNotIn(self.info.token,repr(self.info))

    def test_events_bounded_with_final_state(self):
        for _ in range(1000):
            self.server._event('error',code='synthetic')
        self.server.close()
        events=self.server.drain_events()
        self.assertLessEqual(len(events),128)
        self.assertTrue(any(e.kind=='stopped' for e in events))
        for _ in range(500):
            self.server._event('error',code='synthetic')
        self.server._event('stopped',reason='user')
        for _ in range(500):
            self.server._event('error',code='synthetic')
        self.assertTrue(any(e.kind=='stopped' for e in self.server.drain_events()))

    def test_backpressure_drops_dependent_frames_until_idr(self):
        from ce_connection.network import VideoConfig, NetworkPeer
        self.server._peer=NetworkPeer(self.instance,str(uuid.uuid4()),'test','127.0.0.1')
        self.server._config=VideoConfig(1,1280,720,1280,720,0,(0,0,1280,720),b'fixture')
        self.server._generation=1
        self.server._granted=True
        self.server._pts=-1
        self.server._waiting_idr=False
        self.server._send=lambda *args: None
        for pts in range(4):
            self.server._video_frame(struct.pack('!QB',pts,0)+b'\0\0\0\1\x41\x01',1)
        self.assertIsNone(self.server.take_video())
        self.assertTrue(self.server._waiting_idr)
        self.server._video_frame(struct.pack('!QB',4,0)+b'\0\0\0\1\x41\x01',1)
        self.assertIsNone(self.server.take_video())
        self.server._video_frame(struct.pack('!QB',5,1)+b'\0\0\0\1\x65\x01',1)
        self.assertTrue(self.server.take_video().is_idr)

    def test_pts_regression_has_fixed_failure_code_without_frame_content(self):
        from ce_connection.network import VideoConfig
        self.server._config=VideoConfig(1,1280,720,1280,720,0,(0,0,1280,720),b'fixture')
        self.server._generation=1
        self.server._granted=True
        self.server._pts=100
        self.server._waiting_idr=False
        with self.assertRaisesRegex(NetworkError,'bad_frame'):
            self.server._video_frame(struct.pack('!QB',99,1)+b'\0\0\0\1\x65\x01',1)
        self.assertEqual(self.server._diagnostics()['failure_point'],'pts_regression')
        self.assertNotIn('data',self.server._diagnostics())
