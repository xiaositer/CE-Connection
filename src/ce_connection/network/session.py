"""Single-peer TLS view-only receiver. All socket I/O belongs to one worker."""
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
import base64
import ipaddress
import queue
import socket
import ssl
import struct
import threading
import time
import uuid

from .security import OneTimeToken, certificate_sha256
from .wire import HEADER, NetworkError, decode_json, encode, integer, nal_types, validate_header
from .certificates import verify_private_permissions


@dataclass(frozen=True)
class ListenOptions:
    bind_address: str
    certificate: Path
    private_key: Path
    port: int = 27184


@dataclass(frozen=True)
class PairingInfo:
    address: str
    port: int
    certificate_sha256: str
    token: str = field(repr=False)
    expires_in_seconds: int = 120


@dataclass(frozen=True)
class NetworkPeer:
    app_instance_id: str
    session_id: str
    app_version: str
    remote_address: str


@dataclass(frozen=True)
class VideoConfig:
    generation: int
    width: int
    height: int
    display_width: int
    display_height: int
    rotation: int
    content_rect: tuple[int, int, int, int]
    csd: bytes
    codec: str = 'h264_annexb'
    timebase: str = 'microseconds'


@dataclass(frozen=True)
class EncodedVideo:
    generation: int
    presentation_time_us: int
    is_idr: bool
    data: bytes
    config: VideoConfig


@dataclass(frozen=True)
class NetworkEvent:
    kind: str
    peer: NetworkPeer | None
    metadata: object


@dataclass(frozen=True)
class NetworkMetrics:
    sampled_at_ns: int
    epoch: int
    generation: int
    frames_received: int
    frames_accepted: int
    video_bytes_received: int
    backpressure_events: int
    idr_requests: int
    idr_received: int
    queued_au: int
    queued_bytes: int
    waiting_idr: int


def valid_uuid(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise NetworkError('bad_frame')
    return value


class NetworkSession:
    def __init__(self, options: ListenOptions):
        self.options = options
        self._lock = threading.RLock()
        self._events = deque(maxlen=126)
        self._critical = {}
        self._videos = deque()
        self._commands = queue.Queue(maxsize=8)
        self._tokens = OneTimeToken()
        self._quit = threading.Event()
        self._listener = self._socket = self._thread = None
        self._peer = None
        self._state = 'stopped'
        self._config = None
        self._generation = 0
        self._start_requested = False
        self._granted = False
        self._out_sequence = 0
        self._idr_deadline = None
        self._keyframe_pending = None
        self._last_request = -10.0
        self._metrics_epoch = 0
        self._waiting_idr = False
        self._reset_diagnostics()

    def _reset_diagnostics(self):
        with self._lock:
            self._metrics_epoch += 1
            self._frame_count = self._accepted_count = 0
            self._video_bytes_received = self._backpressure_events = 0
            self._idr_requests = self._idr_received = 0
            self._generation = 0
            self._waiting_idr = False
            self._videos.clear()
        self._phase = 'tls_handshake'
        self._last_kind = 0
        self._config_count = 0
        self._failure_point = 'none'
        self._end_reason = 'network'
        self._pending_bytes = self._buffered_bytes = 0
        self._rx_ping = self._rx_pong = self._tx_ping = self._tx_pong = 0
        self._last_complete_at = time.monotonic()

    def _diagnostics(self):
        # Fixed metadata only: never include payloads, tokens, pins or frame bytes.
        return dict(phase=self._phase, last_message_type=self._last_kind,
                    configs=self._config_count, frames_received=self._frame_count,
                    frames_accepted=self._accepted_count, failure_point=self._failure_point,
                    pending_bytes=self._pending_bytes, buffered_bytes=self._buffered_bytes,
                    rx_ping=self._rx_ping, rx_pong=self._rx_pong,
                    tx_ping=self._tx_ping, tx_pong=self._tx_pong,
                    last_complete_age_ms=max(0,int((time.monotonic()-self._last_complete_at)*1000)))

    @property
    def state(self):
        with self._lock:
            return self._state

    def _event(self, kind, **metadata):
        with self._lock:
            # Coalesce status/config so diagnostics cannot evict final state.
            event = NetworkEvent(kind, self._peer, MappingProxyType(metadata))
            if kind in ('status', 'stopped'):
                self._critical[kind] = event
                return
            if kind == 'video_config':
                self._events = deque((e for e in self._events if e.kind != kind), maxlen=126)
            self._events.append(event)

    def _set_state(self, value):
        with self._lock:
            self._state = value
            if value == 'paired':
                self._critical.pop('stopped', None)
        self._event('status', state=value)

    def drain_events(self):
        with self._lock:
            events = list(self._events) + list(self._critical.values())
            self._events.clear()
            self._critical.clear()
            return events

    def take_video(self):
        with self._lock:
            return self._videos.popleft() if self._videos else None

    def metrics_snapshot(self):
        # At most three AUs: bounded work; no I/O, payload or identity exposed.
        with self._lock:
            return NetworkMetrics(time.monotonic_ns(), self._metrics_epoch,
                                  self._generation, self._frame_count, self._accepted_count,
                                  self._video_bytes_received, self._backpressure_events,
                                  self._idr_requests, self._idr_received, len(self._videos),
                                  sum(len(v.data) for v in self._videos), int(self._waiting_idr))

    def start_listening(self):
        if self._thread and self._thread.is_alive():
            raise NetworkError('busy')
        address = ipaddress.IPv4Address(self.options.bind_address)
        if address.is_unspecified or address.is_multicast or int(address) == 0xffffffff:
            raise NetworkError('invalid_bind_address')
        if type(self.options.port) is not int or not 0 <= self.options.port <= 65535:
            raise NetworkError('invalid_port')
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.options |= ssl.OP_NO_COMPRESSION | ssl.OP_NO_TICKET
        context.num_tickets = 0
        verify_private_permissions(Path(self.options.certificate).parent,
                                   [Path(self.options.certificate), Path(self.options.private_key)])
        context.load_cert_chain(str(self.options.certificate), str(self.options.private_key))
        der = ssl.PEM_cert_to_DER_cert(Path(self.options.certificate).read_text())
        self._fingerprint = certificate_sha256(der)
        identity_file = Path(self.options.certificate).parent / 'server-id'
        self._server_id = valid_uuid(identity_file.read_text().strip())
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.bind((str(address), self.options.port))
            listener.listen(2)
            listener.settimeout(.2)
        except Exception:
            listener.close()
            raise
        self._listener, self._context = listener, context
        self._quit.clear()
        self._state = 'listening'
        info = self.renew_pairing()
        self._thread = threading.Thread(target=self._run, name='ce-network', daemon=True)
        self._thread.start()
        return info

    def renew_pairing(self):
        with self._lock:
            if self._peer or not self._listener:
                raise NetworkError('busy')
            secret = self._tokens.issue()
            return PairingInfo(*self._listener.getsockname(), self._fingerprint, secret.token)

    def request_start(self, max_size=1280, max_fps=30, bit_rate=4_000_000):
        fields = {'max_size': max_size, 'max_fps': max_fps, 'bit_rate': bit_rate}
        for key, low, high in [('max_size', 256, 1920), ('max_fps', 1, 60), ('bit_rate', 100000, 20000000)]:
            integer(fields, key, low, high)
        with self._lock:
            if self._state != 'paired' or self._start_requested:
                raise NetworkError('bad_state')
            try:
                self._commands.put_nowait(('start', fields))
            except queue.Full as exc:
                raise NetworkError('busy') from exc
            self._start_requested = True

    def request_stop(self):
        # Dedicated flag: never blocked behind queued UI commands.
        with self._lock:
            self._stop_requested = True
            self._videos.clear()

    def close(self, timeout=3.0):
        self._quit.set()
        self._tokens.revoke()
        with self._lock:
            sockets = (self._socket, self._listener)
        for sock in sockets:
            if sock:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                sock.close()
        if self._thread:
            self._thread.join(timeout=max(0, min(timeout, 3)))
            if self._thread.is_alive():
                raise NetworkError('close_timeout')
        with self._lock:
            self._videos.clear()
            self._peer = None
        self._set_state('stopped')
        self._event('stopped', reason='user', resources_released=True)

    def _send(self, kind, payload, generation=0):
        self._socket.settimeout(2)
        self._socket.sendall(encode(kind, self._out_sequence, payload, generation))
        if kind == 10:
            self._tx_ping += 1
        elif kind == 11:
            self._tx_pong += 1
        self._out_sequence += 1
        self._socket.settimeout(.1)

    def _run(self):
        while not self._quit.is_set():
            try:
                raw, remote = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                self._reset_diagnostics()
                raw.settimeout(5)
                with self._lock:
                    if self._quit.is_set():
                        raw.close()
                        break
                    self._socket = raw
                    # Publish the actual SSL object before entering blocking handshake.
                    self._socket = self._context.wrap_socket(raw, server_side=True,
                                                            do_handshake_on_connect=False)
                self._socket.do_handshake()
                self._serve(remote[0])
            except NetworkError as exc:
                self._end_reason = 'error'
                code = str(exc)
                if code not in ('version','auth','expired','busy','bad_frame','bad_state','limit','unsupported','codec','timeout','internal'):
                    code = 'internal'
                if isinstance(self._socket, ssl.SSLSocket):
                    try:
                        self._send(14, dict(code=code, fatal=True))
                    except OSError:
                        pass
                self._event('error', code=code, **self._diagnostics())
            except (ValueError, KeyError, TypeError, struct.error):
                self._end_reason = 'error'
                self._event('error', code='bad_frame', origin='local_validation',
                            **self._diagnostics())
            except OSError:
                # Never log peer payloads, token or exception details.
                self._event('error', code='connection_closed', **self._diagnostics())
            finally:
                if self._socket:
                    self._socket.close()
                with self._lock:
                    self._videos.clear()
                    self._peer = None
                self._set_state('listening' if not self._quit.is_set() else 'stopped')
                self._event('stopped', reason=self._end_reason, resources_released=True,
                            **self._diagnostics())

    def _serve(self, remote):
        self._phase = 'hello'
        self._out_sequence = 0
        self._generation = 0
        self._config = None
        self._idr_deadline = None
        self._keyframe_pending = None
        self._last_request = -10
        self._start_requested = self._granted = self._stop_requested = False
        while not self._commands.empty():
            self._commands.get_nowait()
        incoming, sequence, stage = bytearray(), 0, 'hello'
        header = None
        authenticated = False
        now = time.monotonic()
        auth_deadline, read_deadline, last_rx, last_ping = now + 10, now + 5, now, now
        stop_deadline = None
        self._socket.settimeout(.1)
        while not self._quit.is_set():
            now = time.monotonic()
            if not authenticated and now >= auth_deadline:
                self._failure_point = 'auth_deadline'
                raise NetworkError('timeout')
            if now >= read_deadline and (incoming or header or not authenticated):
                self._failure_point = 'read_deadline'
                raise NetworkError('timeout')
            if authenticated:
                sid = self._peer.session_id
                if now - last_rx >= 6 or (self._idr_deadline and now >= self._idr_deadline):
                    self._failure_point = 'idr_deadline' if self._idr_deadline and now >= self._idr_deadline else 'inbound_idle'
                    raise NetworkError('timeout')
                if (self._keyframe_pending or self._idr_deadline) and now - self._last_request >= 1:
                    self._request_keyframe(self._keyframe_pending or 'backpressure')
                if stop_deadline and now >= stop_deadline:
                    return
                if self._stop_requested and stop_deadline is None:
                    self._end_reason = 'user'
                    self._set_state('stopping')
                    self._send(12, {'session_id': sid, 'reason': 'user'})
                    stop_deadline = now + 3
                if now - last_ping >= 2:
                    self._send(10, {'session_id': sid, 'ping_id': int(now) & 0xffffffff})
                    last_ping = now
                try:
                    command, fields = self._commands.get_nowait()
                except queue.Empty:
                    pass
                else:
                    if command == 'start' and not stop_deadline:
                        self._send(6, dict(fields, session_id=sid, codec='h264_annexb', audio=False,
                                           capture_mode='full_display', requested_controls=[]))
                        self._set_state('awaiting_projection')
                        self._phase = 'awaiting_projection'
            try:
                chunk = self._socket.recv(65536)
                if not chunk:
                    self._failure_point = 'peer_eof'
                    return
            except socket.timeout:
                continue
            if not incoming and header is None:
                read_deadline = time.monotonic() + 5
            incoming.extend(chunk)
            self._buffered_bytes = len(incoming)
            self._pending_bytes = 24 if header is None else header[2]
            while True:
                if header is None:
                    if len(incoming) < HEADER.size:
                        break
                    header = validate_header(incoming[:24], sequence)
                    del incoming[:24]
                    self._pending_bytes = header[2]
                    self._buffered_bytes = len(incoming)
                    kind, generation, length = header
                    self._last_kind = kind
                    # Reject forbidden directions/state before accepting a body.
                    if kind not in ((1,) if stage == 'hello' else (3,) if stage == 'auth' else (5, 7, 8, 10, 11, 12, 13, 14)):
                        raise NetworkError('bad_state')
                    read_deadline = time.monotonic() + 5
                kind, generation, length = header
                if len(incoming) < length:
                    break
                payload = bytes(incoming[:length])
                del incoming[:length]
                self._pending_bytes = 24 if incoming else 0
                self._buffered_bytes = len(incoming)
                header, sequence = None, sequence + 1
                last_rx = time.monotonic()
                self._last_complete_at = last_rx
                obj = None if kind == 8 else decode_json(payload)
                if stage == 'hello':
                    if obj.get('versions') != ['2.0'] or obj.get('codecs') != ['h264_annexb'] or obj.get('audio') is not False or obj.get('control_capabilities') != []:
                        raise NetworkError('version')
                    instance = valid_uuid(obj['app_instance_id'])
                    app_version = obj['app_version']
                    if not isinstance(app_version, str):
                        raise NetworkError('bad_frame')
                    self._send(2, dict(version='2.0', server_id=self._server_id, auth_method='one_time_token',
                                       max_json_bytes=16384, max_video_bytes=4194304, heartbeat_ms=2000))
                    stage = 'auth'
                    self._phase = 'auth'
                elif stage == 'auth':
                    if obj.get('app_instance_id') != instance or not self._tokens.consume(obj.get('token')):
                        self._send(14, {'code': 'auth', 'fatal': True})
                        return
                    with self._lock:
                        self._peer = NetworkPeer(instance, str(uuid.uuid4()), app_version, remote)
                    self._send(4, dict(session_id=self._peer.session_id, mode='view_only', control_capabilities=[]))
                    self._set_state('paired')
                    self._event('paired')
                    authenticated, stage = True, 'active'
                    self._phase = 'paired'
                else:
                    if kind != 8 and kind != 14 and obj.get('session_id') != self._peer.session_id:
                        raise NetworkError('auth')
                    if kind == 10:
                        integer(obj, 'ping_id', 0, 0xffffffff)
                        self._rx_ping += 1
                        self._send(11, obj)
                    elif kind == 11:
                        integer(obj, 'ping_id', 0, 0xffffffff)
                        self._rx_pong += 1
                    elif kind in (12, 13):
                        if obj.get('reason') not in ('user', 'projection_revoked', 'locked', 'network', 'error'):
                            raise NetworkError('bad_frame')
                        if kind == 12:
                            self._send(13, dict(session_id=self._peer.session_id, reason=obj['reason'], resources_released=True))
                        self._end_reason = obj['reason']
                        self._phase = 'remote_stop'
                        return
                    elif kind == 14:
                        if obj.get('code') not in ('version','auth','expired','busy','bad_frame','bad_state','limit','unsupported','codec','timeout','internal') or type(obj.get('fatal')) is not bool:
                            raise NetworkError('bad_frame')
                        self._failure_point = 'remote_error'
                        self._end_reason = 'error'
                        self._event('error', code=obj['code'], origin='peer', fatal=obj['fatal'],
                                    **self._diagnostics())
                        return
                    elif kind == 5:
                        if obj.get('control_capabilities') != [] or any(type(obj.get(k)) is not bool for k in ('projection_granted', 'accessibility_enabled', 'user_control_enabled')):
                            raise NetworkError('bad_frame')
                        if obj['state'] not in ('paired', 'awaiting_projection', 'starting', 'streaming', 'stopping', 'stopped') or obj['reason'] not in ('none', 'user', 'permission_denied', 'projection_revoked', 'locked', 'accessibility_disabled', 'network', 'codec_error', 'unsupported'):
                            raise NetworkError('bad_frame')
                        self._granted = obj['projection_granted']
                        if not self._granted:
                            with self._lock:
                                self._videos.clear()
                            self._config = None
                            if self._state == 'streaming':
                                self._end_reason = 'projection_revoked'
                                self._send(12, dict(session_id=self._peer.session_id, reason='projection_revoked'))
                                return
                        self._event('status', **obj)
                    elif stop_deadline:
                        continue
                    elif kind == 7:
                        self._phase = 'video_config'
                        self._video_config(obj, generation)
                    elif kind == 8:
                        with self._lock:
                            self._frame_count += 1
                        self._phase = 'video_frame'
                        self._video_frame(payload, generation)

    def _request_keyframe(self, reason):
        now = time.monotonic()
        if now - self._last_request >= 1:
            self._send(9, dict(session_id=self._peer.session_id, reason=reason), self._generation)
            with self._lock:
                self._idr_requests += 1
            self._last_request = time.monotonic()
            # The response window starts only after a request is actually sent.
            # Retries must never extend an already active recovery deadline.
            if self._idr_deadline is None:
                self._idr_deadline = self._last_request + 2
            self._keyframe_pending = None
        else:
            self._keyframe_pending = reason

    def _video_config(self, obj, generation):
        if not self._start_requested or not self._granted or generation not in (self._generation, self._generation + 1) or generation == 0:
            self._failure_point = 'config_state'
            raise NetworkError('bad_state')
        values = [integer(obj, k, 1, high) for k, high in [('width',4096),('height',4096),('display_width',8192),('display_height',8192)]]
        rotation = integer(obj, 'rotation', 0, 270)
        if rotation not in (0, 90, 180, 270) or obj.get('codec') != 'h264_annexb' or obj.get('timebase') != 'microseconds':
            raise NetworkError('bad_frame')
        rect = obj['content_rect']
        x, y = integer(rect,'x',0,4095), integer(rect,'y',0,4095)
        w, h = integer(rect,'width',1,4096), integer(rect,'height',1,4096)
        if x+w > values[0] or y+h > values[1]:
            raise NetworkError('bad_frame')
        csd = base64.b64decode(obj['csd_base64'], validate=True)
        if len(csd) > 6144 or not {7,8} <= nal_types(csd):
            raise NetworkError('bad_frame')
        config = VideoConfig(generation, *values, rotation, (x,y,w,h), csd)
        if generation == self._generation and config != self._config:
            self._failure_point = 'config_same_generation_changed'
            raise NetworkError('bad_frame')
        if generation != self._generation:
            self._pts = -1
        with self._lock:
            self._generation, self._config = generation, config
            self._config_count += 1
            self._waiting_idr = True
            self._videos.clear()
        self._event('video_config', config=config)
        self._request_keyframe('startup')
        self._phase = 'waiting_idr'

    def _video_frame(self, payload, generation):
        if not self._granted or not self._config or generation != self._generation or len(payload) < 10:
            self._failure_point = 'video_state'
            raise NetworkError('bad_state')
        pts, flags = struct.unpack('!QB', payload[:9])
        types = nal_types(payload[9:])
        idr = bool(flags & 1)
        if flags & ~1:
            self._failure_point = 'frame_flags'
            raise NetworkError('bad_frame')
        if idr != (5 in types):
            self._failure_point = 'idr_flag_mismatch'
            raise NetworkError('bad_frame')
        if pts < self._pts:
            self._failure_point = 'pts_regression'
            raise NetworkError('bad_frame')
        self._pts = pts
        need_request = False
        with self._lock:
            self._video_bytes_received += len(payload)-9
            self._idr_received += int(idr)
            if len(self._videos) >= 3 or sum(len(v.data) for v in self._videos)+len(payload)-9 > 8*1024*1024:
                self._backpressure_events += 1
                self._videos.clear()
                self._waiting_idr = True
                need_request = True
            accepted = not self._waiting_idr or idr
            if accepted:
                self._waiting_idr = False
                self._idr_deadline = None
                self._keyframe_pending = None
                self._videos.append(EncodedVideo(generation, pts, idr, payload[9:], self._config))
                self._accepted_count += 1
        if need_request and not accepted:
            self._request_keyframe('backpressure')
        if accepted:
            self._set_state('streaming')
            self._phase = 'streaming'
