"""Isolated AOA session with a dedicated USB reader and one TLS owner."""
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
import base64
import queue
import socket
import ssl
import struct
import threading
import time
import uuid

from ..protocol.security import OneTimeToken, certificate_sha256
from ..protocol.wire import HEADER, NetworkError, decode_json, encode, integer, nal_types, validate_header
from ..protocol.certificates import verify_private_permissions
from ..protocol.identity import prepare_context
from .usb import AccessoryIdentity, BulkTransport, DeviceSelector
from .tls import BioTLS, ControlWake
from .phone_quality import parse_phone_quality, chart_fields
from .hid import HidDevices, keyboard_bytes, mouse_bytes, touch_bytes
from .hid_auto import AutoCheck
from .touch_diagnostics import TOUCH_COUNTERS, phone_diagnostics


def _release_after_read(reader_thread, bulk):
    """Own this connection's handle until its outstanding libusb call has returned."""
    reader_thread.join()
    try:
        bulk.close()
    except Exception:
        # The terminal event already reports unconfirmed cleanup.
        pass


@dataclass(frozen=True, repr=False)
class Reconnect:
    identity: AccessoryIdentity
    channel: str
    fingerprint: str
    _claimed: object = field(default_factory=threading.Lock, init=False, compare=False)

    def claim(self):
        # A one-way latch. A failed validation also consumes the attempt.
        return self._claimed.acquire(blocking=False)


@dataclass(frozen=True)
class SessionOptions:
    certificate: Path
    private_key: Path
    selector: DeviceSelector
    reconnect: Reconnect | None = field(default=None, repr=False)


@dataclass(frozen=True)
class PairingInfo:
    channel_id: str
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
    received_ns: int | None = field(default=None, compare=False, repr=False)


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


class AoaSession:
    def __init__(self, options: SessionOptions):
        self.options = options
        self._lock = threading.RLock()
        self._events = deque(maxlen=126)
        self._critical = {}
        self._videos = deque()
        self.video_ready = threading.Event()
        self._commands = queue.Queue(maxsize=8)
        self._tokens = OneTimeToken()
        self._quit = threading.Event()
        self._socket = self._thread = None
        self._bulk = self._hid = None
        self._input_commands = queue.Queue(maxsize=64)
        self._control_id = 0
        self._touch_mode=self._contact=self._touch_mt=False
        self._touch_motion=None
        self._auto = None
        self._last_buttons = 0
        self._motion = None
        self._input_release = threading.Event()
        self._control_requested = self._remote_control = False
        self._enable_queued = self._disable_needed = False
        self._peer_released = False
        self._control_caps = []
        self.scan_control = False
        self._paused = self._neutral_pending = False
        self._input_deadline = 0.0
        self._pairing_deadline = 0.0
        self.reconnect = None
        self._resume = options.reconnect
        self._expected = None
        self._cleanup_failed = False
        self._peer = None
        self._state = 'stopped'
        self._config = None
        self._generation = 0
        self._start_requested = False
        self._chart_version = 1
        self._granted = False
        self._out_sequence = 0
        self._idr_deadline = None
        self._keyframe_pending = None
        self._last_request = -10.0
        self._metrics_epoch = 0
        self._waiting_idr = False
        self._accessory_verified = False
        self._authenticated = False
        self._reconnect_eligible = False
        self._reconnect_reason = 'not_evaluated'
        self._stop_stage = 'usb_open'
        self._scan_cancel_latched = None
        self._reset_diagnostics()

    def _reset_diagnostics(self):
        with self._lock:
            self._metrics_epoch += 1
            self._frame_count = self._accepted_count = 0
            self._video_bytes_received = self._backpressure_events = 0
            self._idr_requests = self._idr_received = 0
            self._max_queue_ms = self._last_idr_ms = -1
            self._peak_au = 0
            self._generation = 0
            self._waiting_idr = False
            self._videos.clear()
        self._phase = 'tls_handshake'
        self._last_kind = 0
        self._read_stage = 'none'
        self._rx_messages = self._rx_plain_bytes = self._rx_polls_expired = 0
        self._out_sequence = 0
        self._config_count = 0
        self._failure_point = 'none'
        self._stop_source = None
        self._write_kind = 0
        self._first_error = None
        self._ping_sent = None
        self._phone = None
        self._io_metrics = dict(drop_superseded=0, drop_overflow=0, drop_wait_idr=0)
        self._io_metrics.update(bp_frames=0, bp_bytes=0, bp_age=0, bp_stale=0)
        self._last_move_ns=0
        self._io_metrics.update(dict.fromkeys(TOUCH_COUNTERS,0))
        self._diag_contact=False
        self._diag_grant=None
        self._diag_started=False
        self._io_metrics.update(touch_sent=0,touch_wait_count=0,touch_wait_total_us=0,
                                touch_wait_max_us=0,touch_failed=0)
        self._io_metrics.update(control_requests=0,control_grants=0,control_releases=0,
                                control_expired=0,control_stale=0,control_overflow=0)
        self._io_metrics.update(control_wakes=0,control_wait_total_us=0,control_wait_max_us=0,
                                move_sent=0,move_gap_count=0,move_gap_total_us=0,move_gap_max_us=0)
        self._io_metrics.update(control_wait_count=0,control_wait_total_ms=0,
                                control_wait_max_ms=0,control_depth_peak=0,control_merged=0,
                                keyboard_wait_count=0,keyboard_wait_max_ms=0)
        self._end_reason = 'network'
        self._pending_bytes = self._buffered_bytes = 0
        self._rx_ping = self._rx_pong = self._tx_ping = self._tx_pong = 0
        self._last_complete_at = time.monotonic()
        self._accessory_verified = False
        self._authenticated = False
        self._reconnect_eligible = False
        self._reconnect_reason = 'not_evaluated'
        self._stop_stage = 'usb_open'

    def diagnostics_snapshot(self) -> dict:
        # Observational counters only. Never share the mutable worker state.
        with self._lock:
            return self._diagnostics()

    def _record_error(self, code, **metadata):
        # All callers validate code against a fixed enum before recording it.
        if self._first_error is None:
            self._first_error = (code, self._diagnostics())
            if self._stop_source is None:
                self._stop_source = 'local_error'
                self._end_reason = 'error'
            self._event('error', code=code, **metadata, **self._first_error[1])

    def _receive_quality(self,obj):
        previous=self._phone[0] if self._phone else None
        values=parse_phone_quality(obj.get('phone_quality'),previous,obj.get('phone_pressure'),obj.get('phone_sync'))
        if values is not None:
            chart=chart_fields(obj.get('chart'))
            if chart.get('chart_v')==self._chart_version:
                values.update(chart)
            self._phone=(values,time.monotonic_ns())

    def _diagnostics(self):
        # Fixed metadata only: never include payloads, tokens, pins or frame bytes.
        extra = self._io_metrics.copy()
        phone=self._phone
        if phone:
            extra.update(phone[0])
            extra['phone_age_ms']=(time.monotonic_ns()-phone[1])//1000000
        bulk = getattr(self, '_bulk', None)
        for attr in ('reads', 'writes'):
            stats = getattr(bulk, attr, None)
            if stats is not None and hasattr(stats, 'snapshot'):
                extra.update(stats.snapshot('usb_'+attr[:-1]+'_'))
        stream = self._socket
        if hasattr(stream, 'incoming') and hasattr(stream, 'outgoing'):
            extra.update(tls_in_bytes=stream.incoming.pending, tls_out_bytes=stream.outgoing.pending)
            if getattr(stream, 'reader', None):
                extra.update(stream.reader.snapshot())
        return dict(**extra, control_depth=self._input_commands.qsize(),
                    phase=self._phase, last_message_type=self._last_kind, write_kind=self._write_kind,
                    read_stage=self._read_stage, rx_messages=self._rx_messages,
                    tx_messages=self._out_sequence, rx_plain_bytes=self._rx_plain_bytes,
                    rx_polls_expired=self._rx_polls_expired,
                    configs=self._config_count, frames_received=self._frame_count,
                    frames_accepted=self._accepted_count, failure_point=self._failure_point,
                    pending_bytes=self._pending_bytes, buffered_bytes=self._buffered_bytes,
                    rx_ping=self._rx_ping, rx_pong=self._rx_pong,
                    tx_ping=self._tx_ping, tx_pong=self._tx_pong,
                    accessory_verified=self._accessory_verified,
                    authenticated=self._authenticated,
                    reconnect_eligible=self._reconnect_eligible,
                    reconnect_reason=self._reconnect_reason,
                    stop_stage=self._stop_stage,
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

    def _check_pressure(self, now, incoming=0):
        # Under _lock. Only the network loop sends requests, never the decoder.
        if self._videos and now >= self._videos[0][0] + .1:
            cause = 'bp_age'
            self._io_metrics['bp_stale'] += len(self._videos)
        elif incoming and len(self._videos) >= 5:
            cause = 'bp_frames'
        elif incoming and sum(len(v.data) for _,v in self._videos)+incoming > 8*1024*1024:
            cause = 'bp_bytes'
        else:
            return False
        self._io_metrics[cause] += 1
        self._backpressure_events += 1
        self._io_metrics['drop_overflow'] += len(self._videos)
        self._videos.clear()
        self._waiting_idr = True
        self._keyframe_pending = 'backpressure'
        return True

    def take_video(self):
        with self._lock:
            now = time.monotonic()
            if not self._videos or self._check_pressure(now):
                return None
            queued_at, video = self._videos.popleft()
            self._max_queue_ms = max(self._max_queue_ms, int((now-queued_at)*1000))
            return video

    def video_timing_snapshot(self) -> tuple[int, int, int]:
        """Local dequeue peak ms, latest requested IDR wait ms (-1 if absent), peak queued AU."""
        with self._lock:
            return self._max_queue_ms, self._last_idr_ms, self._peak_au

    def metrics_snapshot(self):
        # At most five AUs: bounded work; no I/O, payload or identity exposed.
        with self._lock:
            return NetworkMetrics(time.monotonic_ns(), self._metrics_epoch,
                                  self._generation, self._frame_count, self._accepted_count,
                                  self._video_bytes_received, self._backpressure_events,
                                  self._idr_requests, self._idr_received, len(self._videos),
                                  sum(len(v.data) for _,v in self._videos), int(self._waiting_idr))

    def start(self):
        if self._thread and self._thread.is_alive():
            raise NetworkError('busy')
        if not isinstance(self.options.selector,DeviceSelector):
            raise NetworkError('usb_topology')
        context,self._fingerprint,self._server_id = prepare_context(self.options.certificate,self.options.private_key)
        self._context = context
        resume, self._resume = self._resume, None
        self.reconnect = self._expected = None
        if resume is not None:
            if (not resume.claim() or resume.identity.selector != self.options.selector
                    or resume.fingerprint != self._fingerprint):
                raise NetworkError('usb_replug_required')
            self._expected, self._channel_id = resume.identity, resume.channel
        else:
            self._channel_id = str(uuid.uuid4())
        self._cleanup_failed = False
        with self._lock:
            self._scan_cancel_latched = None
        self._quit.clear()
        self._input_release.clear()
        self._clear_inputs()
        self._peer_released = False
        self._tokens.revoke()
        self._state = 'draining' if resume else 'connecting'
        info = None if resume else self.renew_pairing()
        self._thread = threading.Thread(target=self._run, name='ce-v3-aoa', daemon=True)
        self._thread.start()
        return info

    def renew_pairing(self):
        with self._lock:
            if self._peer or self._state not in ('connecting','awaiting_app','awaiting_tls'):
                raise NetworkError('busy')
            secret = self._tokens.issue()
            self._pairing_deadline = time.monotonic()+120
            return PairingInfo(self._channel_id,self._fingerprint,secret.token)

    def request_start(self, max_size=1920, max_fps=60, bit_rate=8_000_000):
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
            cancelling = self._state in ('draining','connecting','awaiting_app','awaiting_tls')
            if cancelling:
                self._latch_cancel_locked()
        self.release_inputs()
        if cancelling:
            self._tokens.revoke()
            self._quit.set()

    def close(self, timeout=3.0):
        budget = max(0, min(timeout, 3))
        deadline = time.monotonic()+budget
        if self._thread and self._thread.is_alive() and self._peer is not None:
            self.request_stop()
            self._thread.join(max(0, budget-1))
        with self._lock:
            self._latch_cancel_locked()
        self._quit.set()
        self._tokens.revoke()
        self.release_inputs()
        if self._thread:
            self._thread.join(timeout=max(0, deadline-time.monotonic()))
            if self._thread.is_alive():
                raise NetworkError('close_timeout')
        with self._lock:
            self._videos.clear()
            self._peer = None
        self._set_state('stopped')

    def _latch_cancel_locked(self):
        # Only the first cancellation decision counts. A repeated stop or close
        # must not turn a non-scan cancel into a reconnect-eligible one.
        if self._scan_cancel_latched is None:
            self._scan_cancel_latched = (
                self._state == 'awaiting_app'
                and time.monotonic() < self._pairing_deadline)

    def _send(self, kind, payload, generation=0):
        self._socket.settimeout(2)
        packet = encode(kind, self._out_sequence, payload, generation)
        try:
            self._socket.sendall(packet)
        except Exception as exc:
            if self._first_error is None:
                self._write_kind = kind
                usb_failure = isinstance(exc, NetworkError) and str(exc) in (
                    'usb_timeout', 'usb_disconnected', 'usb_permission', 'usb_control')
                self._failure_point = 'usb_write' if usb_failure else 'protocol_write'
            raise
        if kind == 10:
            self._tx_ping += 1
        elif kind == 11:
            self._tx_pong += 1
        self._out_sequence += 1
        self._socket.settimeout(.1)

    def _clear_inputs(self):
        self._contact=False
        self._touch_motion=None
        self._last_move_ns=0
        self._motion = None
        self._last_buttons = 0
        while True:
            try:
                self._input_commands.get_nowait()
            except queue.Empty:
                return

    def _wake_control(self):
        reader=getattr(self._socket,'reader',None)
        if reader is not None:reader.wake_control()

    def _queue_input(self, kind, data):
        # The producer and dequeue both hold _lock. Never move a button edge.
        motion = kind=='mouse' and data[0]==self._last_buttons and not data[-1]
        now=time.perf_counter_ns()
        drag=kind=='touch' and self._contact and data[0]
        if drag and self._touch_motion is not None and now-self._touch_motion[2]<2_000_000:
            self._touch_motion[1]=data
            self._io_metrics['touch_move_queued']+=1
            self._io_metrics['touch_move_merged']+=1
            self._io_metrics['control_merged']+=1
            return
        if motion and self._motion is not None and now-self._motion[2]<2_000_000:
            # Sum relative displacement without losing direction reversals or wrapping int8.
            x,y=struct.unpack('bb',self._motion[1][1:3])
            dx,dy=struct.unpack('bb',data[1:3])
            if x*dx>=0 and y*dy>=0 and max(abs(x+dx),abs(y+dy))<=127:
                self._motion[1]=mouse_bytes(x+dx,y+dy,data[0])
                self._io_metrics['control_merged']+=1
                return
        item=[kind,data,now]
        try:
            self._input_commands.put_nowait(item)
            self._wake_control()
            if kind=='touch':
                phase='move' if drag else 'down' if data[0] else 'up'
                self._io_metrics[f'touch_{phase}_queued']+=1
            if kind!='enable':
                self._io_metrics['control_depth_peak']=max(self._io_metrics['control_depth_peak'],
                                                            self._input_commands.qsize())
            self._motion=item if motion else None
            self._touch_motion=item if drag else None
            if kind=='mouse':self._last_buttons=data[0]
        except queue.Full:
            self._io_metrics['control_overflow']+=1
            self.release_inputs()
            raise NetworkError('busy') from None

    def set_control_enabled(self, enabled, *, touch=False, mt=False):
        if type(enabled) is not bool or type(touch) is not bool or type(mt) is not bool or (mt and not touch):
            raise NetworkError('bad_input')
        if enabled:
            with self._lock:
                if (self._state!='streaming' or not self._peer or not self._granted or not self._control_caps
                        or getattr(self,'_stop_requested',False) or self._quit.is_set()):
                    raise NetworkError('control_disabled')
                if self._input_release.is_set():
                    raise NetworkError('busy')
                if self._control_requested or self._remote_control or self._enable_queued:
                    if touch!=self._touch_mode or mt!=self._touch_mt:raise NetworkError('busy')
                    return self._control_id
                if touch and 'aoa_mouse' not in self._control_caps:raise NetworkError('unsupported')
                self._touch_mode=touch
                self._touch_mt=mt
                self._control_id += 1
                self._enable_queued = True
                try:
                    self._queue_input('enable',self._control_id)
                    return self._control_id
                except Exception:
                    self._enable_queued = False
                    raise
        else:
            self.release_inputs()

    def _require_control(self, capability):
        with self._lock:
            if (self._paused or not self._control_requested or not self._remote_control or not self._granted
                    or self._state!='streaming' or capability not in self._control_caps
                    or self._input_release.is_set()):
                raise NetworkError('control_disabled')

    def keyboard_report(self, modifiers, keys):
        data = keyboard_bytes(modifiers,keys)
        with self._lock:
            self._require_control('aoa_keyboard')
            if self._auto is not None:return
            self._queue_input('keyboard',data)

    def mouse_report(self, x, y, buttons=0, wheel=0):
        data = mouse_bytes(x,y,buttons,wheel)
        with self._lock:
            self._require_control('aoa_mouse')
            if self._auto is not None:return
            if self._touch_mode:raise NetworkError('control_disabled')
            self._queue_input('mouse',data)

    def touch_report(self,x,y,down):
        data=touch_bytes(x,y,down)
        with self._lock:
            self._require_control('aoa_mouse')
            if not self._touch_mode:raise NetworkError('control_disabled')
            if self._auto is not None or (not down and not self._contact):return
            self._queue_input('touch',data)
            self._contact=down

    def _touch_tag(self):
        return dict(touch_v=1) if self._touch_mode else {}

    def _touch_failed(self):
        self._io_metrics['touch_failed']+=1
        self._disable_control('touch_unavailable')
        self._send(15,dict(session_id=self._peer.session_id,enabled=False))

    def input_keepalive(self):
        with self._lock:
            if not self._control_requested or not self._remote_control or time.monotonic()>=self._input_deadline:
                raise NetworkError('control_disabled')
            self._input_deadline = time.monotonic()+2

    def pause_inputs(self, paused):
        """Queue neutral reports on the USB owner; never resume old queued input."""
        with self._lock:
            if not self._remote_control or self._input_release.is_set():
                return False
            if paused and self._auto is not None:
                self.release_inputs()
                return False
            if paused and not self._paused:
                self._clear_inputs()
                self._neutral_pending=True
                self._wake_control()
            self._paused=paused
            return True

    def release_inputs(self):
        with self._lock:
            active = self._control_requested or self._remote_control or bool(self._hid and self._hid.registered)
            if not active and not self._enable_queued:
                return
            self._disable_needed = self._disable_needed or active
            self._control_requested = False
            self._input_release.set()
            self._wake_control()

    def confirm_hid_focus(self, control_id, step):
        """Only the UI thread can confirm an active, focused display for this step."""
        with self._lock:
            if (self._auto is not None and self._control_id==control_id
                    and self._auto.step==step and self._auto_valid()):
                self._auto.focused=True

    def _auto_valid(self):
        now=time.monotonic()
        return (not self._paused and not self._neutral_pending and self._auto is not None and not self._auto.expired(now)
                and self._remote_control and self._control_requested and self._granted
                and self._state=='streaming' and not self._stop_requested and not self._quit.is_set()
                and not self._input_release.is_set() and now<self._input_deadline
                and {'aoa_mouse','aoa_keyboard'}.issubset(self._control_caps))

    def _abort_auto(self,cause):
        self._disable_control('stopped',hid_result=3,hid_steps=0,hid_cause=cause)
        self._send(15,dict(session_id=self._peer.session_id,enabled=False))

    def _auto_signal(self,signal):
        with self._lock:
            held=False
            if self._auto is None:
                self._auto=AutoCheck(self._touch_mode)
                held=self._touch_mode and (self._contact or self._hid.contact is not None)
                self._clear_inputs()
            check=self._auto
            previous=check.step
            valid=not held and self._auto_valid() and check.accept(signal,self._control_id,time.monotonic())
        if not valid:
            self._abort_auto(check.expired(time.monotonic()) or 11)
        elif check.step!=previous:
            self._event('hid_progress',control_id=self._control_id,hid_step=check.step,hid_skip=check.skips[-1],**self._touch_tag())
            self._send(15,dict(session_id=self._peer.session_id,enabled=True,
                               control_id=self._control_id,hid_auto_nonce=check.nonce,**self._touch_tag()))

    def _touch_diagnostic(self,obj,start):
        # Pure observation. The grant is kept only in memory to pair a late
        # cancellation summary after local release, never persisted.
        if (self._diag_grant is None or self._diag_grant!=self._control_id
                or type(obj.get('control_id')) is not int or obj['control_id']!=self._diag_grant
                or type(obj.get('touch_v')) is not int or obj['touch_v']!=1):
            return
        with self._lock:
            snapshot={k:self._io_metrics[k] for k in TOUCH_COUNTERS}
            snapshot["touch_profile"]=2 if self._touch_mt else 1
        if start:
            if (self._diag_started or self._auto is not None or self._input_release.is_set()
                    or not self._remote_control or not self._control_requested or not self._granted
                    or self._state!='streaming' or self._stop_requested or time.monotonic()>=self._input_deadline
                    or obj.get('reason')!='user' or type(obj.get('touch_diag_start')) is not int
                    or obj['touch_diag_start']!=1 or 'hid_auto' in obj or 'touch_diag' in obj):
                return
            self._diag_started=True
            self._event('touch_diag_start',touch_v=1,**snapshot)
        else:
            data=phone_diagnostics(obj.get('touch_diag'))
            if data is None:return
            paired=int(self._diag_started and data['manual']==1)
            self._diag_grant=None
            self._event('touch_diag',touch_v=1,touch_diag=data,touch_diag_pair=paired,**snapshot)
            return bool(paired)

    def _control_state(self,obj):
        if ('touch_diag_start' in obj or 'touch_diag' in obj) and obj.get('enabled') is not False:
            if obj.get('enabled') is True:self._touch_diagnostic(obj,True)
            return
        paired_diag=False
        if 'touch_diag' in obj and obj.get('enabled') is False:
            paired_diag=self._touch_diagnostic(obj,False) is True
        if type(obj.get('enabled')) is not bool or obj.get('reason') not in ('user','denied','locked','stopped'):
            raise NetworkError('bad_frame')
        if self._stop_requested:return
        number=obj.get('control_id')
        if type(number) is int and 0<number<self._control_id:
            self._io_metrics['control_stale']+=1
            return
        matched=type(number) is int and number==self._control_id and self._control_requested and not self._input_release.is_set()
        mode_ok=(type(obj.get('touch_v')) is int and obj['touch_v']==1) if self._touch_mode else 'touch_v' not in obj
        if obj['enabled']:
            if matched and not mode_ok:
                self._touch_failed()
                return
            if 'hid_auto' in obj:
                if matched and self._remote_control and obj['reason']=='user':
                    self._auto_signal(obj['hid_auto'])
                elif self._auto is not None:
                    self._abort_auto(11)
                return
            if not matched or self._remote_control:return
            if obj['reason']!='user' or not self._granted or self._state!='streaming':
                raise NetworkError('bad_state')
            self._remote_control = True
            if self._touch_mode:
                try:self._hid.enable(self._control_caps,touch=True,mt=self._touch_mt)
                except NetworkError as exc:
                    if str(exc)=='hid_release_failed':
                        self._cleanup_failed=True
                        self._event('error',code='hid_release_failed')
                    self._touch_failed()
                    return
            else:
                self._hid.enable(self._control_caps)
            self._input_deadline = time.monotonic()+2
            self._io_metrics['control_grants']+=1
            self._diag_contact=False
            self._diag_grant=self._control_id if self._touch_mode else None
            self._diag_started=False
            # Status is coalesced and drained after ordered events. A pre-grant
            # false flag must not undo a newer grant in the same UI batch.
            with self._lock:
                status=self._critical.get('status')
                if status and status.metadata.get('user_control_enabled') is False:
                    fields=dict(status.metadata)
                    fields.pop('user_control_enabled')
                    self._event('status',**fields)
            self._event('control',enabled=True,reason='user',control_id=self._control_id,**self._touch_tag())
            return
        if type(number) is int and number<self._control_id and not self._remote_control:return
        result={}
        test=obj.get('hid_test')
        if mode_ok and matched and obj['reason']=='user' and self._auto_valid():
            result=self._auto.summary(test)
        elif (mode_ok and matched and self._auto is None and self._remote_control and self._granted
                and self._state=='streaming' and time.monotonic()<self._input_deadline
                and obj['reason']=='user' and type(test) is dict and test.get('result')==2):
            # A cancellation can overtake the first pulse when the phone drains its queue.
            result=AutoCheck(self._touch_mode).summary(test)
        if (self.scan_control and mode_ok and matched and self._touch_mode and self._remote_control
                and self._granted and self._state=='streaming' and time.monotonic()<self._input_deadline
                and obj['reason']=='user' and (result or paired_diag)):
            result['test_finished']=True
        self._disable_control(obj['reason'],**result)

    def _disable_control(self, reason, **summary):
        with self._lock:
            if self._auto is not None and not summary:
                summary=dict(hid_result=2,hid_steps=0,hid_cause=3)
            summary.update(self._touch_tag())
            self._paused=self._neutral_pending=False
            self._touch_mode=False
            self._auto=None
            changed = self._control_requested or self._remote_control or self._enable_queued or bool(self._hid and self._hid.registered)
            self._control_requested = self._remote_control = False
            self._enable_queued = self._disable_needed = False
            self._input_release.clear()
            self._clear_inputs()
            control_id=self._control_id
        errors = self._hid.disable() if self._hid else ()
        if errors:
            self._cleanup_failed = True
            self._event('error',code='hid_release_failed')
        if changed or errors:
            self._io_metrics['control_releases']+=1
            self._event('control',enabled=False,reason=reason,control_id=control_id,**summary)

    def _control_tick(self):
        if self._auto is not None and not self._input_release.is_set():
            if not self._auto_valid():
                self._abort_auto(self._auto.expired(time.monotonic()) or 3)
                return
            try:self._auto.perform(self._hid,self._auto_valid)
            except NetworkError:
                if not self._touch_mode:raise
                self._touch_failed()
                return
        if self._input_release.is_set() or (self._remote_control and time.monotonic()>=self._input_deadline):
            with self._lock:
                notify = self._disable_needed or self._control_requested or self._remote_control or bool(self._hid and self._hid.registered)
            expired=not self._input_release.is_set() and self._remote_control
            if expired:self._io_metrics['control_expired']+=1
            self._disable_control('expired' if expired else 'stopped')
            if notify:
                self._send(15,dict(session_id=self._peer.session_id,enabled=False))
        with self._lock:
            neutral=self._neutral_pending
            self._neutral_pending=False
        if neutral:
            try:
                if 1 in self._hid.registered:self._hid.keyboard(bytes(8))
                if 2 in self._hid.registered:self._hid.mouse(bytes(4))
                if 3 in self._hid.registered and self._hid.contact is not None:
                    self._hid.touch(self._hid.contact)
                    self._diag_contact=False
            except NetworkError:
                self.release_inputs()
                return
        for _ in range(8):
            try:
                with self._lock:
                    if self._input_release.is_set() or self._paused or self._neutral_pending:break
                    item=self._input_commands.get_nowait()
                    if item is self._motion:self._motion=None
                    if item is self._touch_motion:self._touch_motion=None
                    kind,data,queued=item
                if kind!='enable':
                    wait_us=(time.perf_counter_ns()-queued)//1000
                    wait=wait_us//1000
                    metrics=self._io_metrics
                    metrics['control_wait_total_us']+=wait_us
                    metrics['control_wait_max_us']=max(metrics['control_wait_max_us'],wait_us)
                    metrics['control_wait_ms']=wait
                    metrics['control_wait_max_ms']=max(metrics['control_wait_max_ms'],wait)
                    metrics['control_wait_total_ms']+=wait
                    metrics['control_wait_count']+=1
                    if kind=='touch':
                        metrics['touch_wait_count']+=1
                        metrics['touch_wait_total_us']+=wait_us
                        metrics['touch_wait_max_us']=max(metrics['touch_wait_max_us'],wait_us)
                    if kind=='keyboard':
                        metrics['keyboard_wait_max_ms']=max(metrics['keyboard_wait_max_ms'],wait)
                        metrics['keyboard_wait_count']+=1
            except queue.Empty:
                break
            if kind=='enable':
                with self._lock:
                    self._enable_queued = False
                    if self._input_release.is_set() or not self._granted or self._state!='streaming':
                        continue
                    self._control_requested = True
                    self._remote_control = False
                self._send(15,dict(session_id=self._peer.session_id,enabled=True,control_id=data,hid_auto_v=2,**({'scan_control_v':1} if self.scan_control else {}),**self._touch_tag()))
                self._io_metrics['control_requests']+=1
            elif not self._paused and not self._neutral_pending and self._control_requested and self._remote_control and self._granted and self._state=='streaming':
                if kind=='keyboard' and 'aoa_keyboard' in self._control_caps:
                    self._hid.keyboard(data)
                elif kind=='touch' and self._touch_mode:
                    phase='up' if not data[0] else 'move' if self._diag_contact else 'down'
                    prefix=f'touch_{phase}_'
                    metrics[prefix+'wait_total_us']+=wait_us
                    metrics[prefix+'wait_max_us']=max(metrics[prefix+'wait_max_us'],wait_us)
                    started=time.perf_counter_ns()
                    try:self._hid.touch(data)
                    except NetworkError:
                        self._touch_failed()
                        return
                    duration=(time.perf_counter_ns()-started)//1000
                    self._diag_contact=bool(data[0])
                    metrics[prefix+'sent']+=1
                    metrics[prefix+'send_total_us']+=duration
                    metrics[prefix+'send_max_us']=max(metrics[prefix+'send_max_us'],duration)
                    metrics['touch_sent']+=1
                elif kind=='mouse' and not self._touch_mode and 'aoa_mouse' in self._control_caps:
                    self._hid.mouse(data)
                    if data[1] or data[2]:
                        now=time.perf_counter_ns()
                        gap=(now-self._last_move_ns)//1000
                        metrics['move_sent']+=1
                        if self._last_move_ns and gap<=50000:
                            metrics['move_gap_count']+=1
                            metrics['move_gap_total_us']+=gap
                            metrics['move_gap_max_us']=max(metrics['move_gap_max_us'],gap)
                        self._last_move_ns=now
        if not self._input_commands.empty():self._wake_control()

    def _drain_reconnect(self):
        # Only before publishing pairing material. Never classify/discard TLS records.
        start = quiet_since = time.monotonic()
        deadline = start + 1
        metrics = self._io_metrics
        metrics.update(drain_bytes=0, drain_quiet=0)
        try:
            while not self._quit.is_set():
                left = deadline-time.monotonic()
                if left <= 0 or metrics['drain_bytes'] > 262144-16384:
                    raise NetworkError('usb_replug_required')
                try:
                    chunk = self._bulk.read(timeout=min(.1,left))
                except socket.timeout:
                    chunk = None
                now = time.monotonic()
                if chunk:
                    metrics['drain_bytes'] += len(chunk)
                    quiet_since = now
                elif now < deadline and now-quiet_since >= .2:
                    metrics['drain_quiet'] = 1
                    return
            raise NetworkError('usb_cancelled')
        finally:
            metrics['drain_ms'] = int((time.monotonic()-start)*1000)

    def _reconnect_decision(self, opened, identity, cleanup_ok, first_error,
                            tls_received, operation, authenticated):
        if not opened:
            return False, 'not_opened'
        if not isinstance(identity, AccessoryIdentity):
            return False, 'no_identity'
        if not cleanup_ok:
            return False, 'cleanup_failed'
        if authenticated:
            if first_error not in ('usb_disconnected','usb_permission','auth','tls'):
                return True, 'none'
            return False, 'error'
        if first_error != 'none':
            return False, 'error'
        if tls_received:
            return False, 'tls_received'
        # Only a user-cancelled wait for the first QR scan, before any TLS byte.
        if operation == 'awaiting_app' and self._scan_cancel_latched is True:
            return True, 'none'
        return False, 'not_scan_cancel'

    def _run(self):
        tls_ready = False
        opened = False
        tls_received = False
        operation = 'usb_open'
        cleanup_ok = True
        try:
            self._reset_diagnostics()
            self._bulk = BulkTransport(self.options.selector,self._quit)
            self._bulk.open(self._channel_id, expected=self._expected)
            opened = True
            self._accessory_verified = isinstance(
                getattr(self._bulk, 'accessory_identity', None), AccessoryIdentity)
            if self._expected is not None:
                operation = 'reconnect_drain'
                self._stop_stage = 'reconnect_drain'
                self._drain_reconnect()
                if self._quit.is_set():
                    return
                self._pairing_deadline = time.monotonic()+120
            self._hid = HidDevices(self._bulk)
            self._set_state('awaiting_app')
            operation = 'awaiting_app'
            self._stop_stage = 'awaiting_scan'
            # User permissions/scanning do not consume the five-second TLS window.
            while not self._quit.is_set():
                with self._lock:
                    expired = time.monotonic()>=self._pairing_deadline
                if expired:
                    raise NetworkError('expired')
                try:
                    first = self._bulk.read()
                except socket.timeout:
                    continue
                if first:
                    tls_received = True
                    break
            else:
                return
            self._set_state('awaiting_tls')
            operation = 'tls_handshake'
            self._stop_stage = 'tls_handshake'
            self._socket = BioTLS(self._context,self._bulk)
            self._socket.incoming.write(first)
            self._socket.start_reader()
            self._socket.do_handshake()
            tls_ready = True
            operation = 'protocol'
            self._stop_stage = 'protocol'
            self._serve('usb')
        except NetworkError as exc:
            code = str(exc)
            allowed = {'version','auth','expired','busy','bad_frame','bad_state','limit','unsupported',
                       'codec','timeout','internal','usb_unavailable','usb_ambiguous','usb_topology',
                       'usb_permission','usb_disconnected','usb_descriptor','usb_timeout','usb_cancelled',
                       'usb_control','usb_driver_missing','usb_replug_required','usb_hub','hid_release_failed','tls'}
            code = code if code in allowed else 'internal'
            if code=='hid_release_failed':
                self._cleanup_failed = True
            if self._quit.is_set() and code == 'usb_cancelled':
                if self._stop_source is None:
                    self._end_reason = 'user'
            else:
                self._record_error(code, operation=operation)
            # Unknown write progress: never send another record on this failed stream.
            if (tls_ready and not self._quit.is_set() and not self._write_kind
                    and getattr(self._socket, 'write_failed', False) is not True):
                try:
                    self._send(14,dict(code=code if code in ('version','auth','expired','busy','bad_frame',
                               'bad_state','limit','unsupported','codec','timeout','internal') else 'internal',fatal=True))
                except Exception:
                    pass
        except (ValueError,KeyError,TypeError,struct.error):
            self._record_error('bad_frame',origin='local_validation')
        except Exception:
            self._record_error('tls' if operation=='tls_handshake' else 'usb_internal' if operation in ('usb_open','awaiting_app') else 'internal',
                        operation=operation)
        finally:
            if self._quit.is_set() and self._stop_source in (None,'local_stop') and self._end_reason=='network':
                self._end_reason = 'user'
            first_error, diagnostics = self._first_error or ('none', self._diagnostics())
            source = self._stop_source or 'local_stop'
            self._tokens.revoke()
            if self._hid:
                try:
                    cleanup_ok = not bool(self._hid.disable())
                except Exception:
                    cleanup_ok = False
            cleanup_ok = cleanup_ok and not self._cleanup_failed
            reader_thread = None
            if self._socket:
                reader_thread = getattr(getattr(self._socket, 'reader', None), 'thread', None)
                try:
                    self._socket.close()
                except Exception:
                    cleanup_ok = False
                self._socket = None
            if self._bulk:
                try:
                    if reader_thread is not None and reader_thread.is_alive() is True:
                        cleanup_ok = False
                        threading.Thread(target=_release_after_read, args=(reader_thread, self._bulk),
                                         daemon=True, name='aoa-deferred-release').start()
                    else:
                        self._bulk.close()
                except Exception:
                    cleanup_ok = False
            with self._lock:
                identity = getattr(self._bulk, 'accessory_identity', None)
                authenticated = self._peer is not None
                verified = opened and isinstance(identity, AccessoryIdentity)
                eligible, reason = self._reconnect_decision(
                    opened, identity, cleanup_ok, first_error, tls_received,
                    operation, authenticated)
                if eligible:
                    self.reconnect = Reconnect(identity, self._channel_id, self._fingerprint)
                self._accessory_verified = verified
                self._authenticated = authenticated
                self._reconnect_eligible = eligible
                self._reconnect_reason = reason
                self._stop_stage = {'usb_open':'usb_open','reconnect_drain':'reconnect_drain',
                    'awaiting_app':'awaiting_scan','tls_handshake':'tls_handshake',
                    'protocol':'protocol'}.get(operation,'usb_open')
                self._videos.clear()
                self._peer = None
                self._control_requested = self._remote_control = False
                self._auto = None
            self._clear_inputs()
            diagnostics = dict(diagnostics, accessory_verified=verified,
                authenticated=authenticated, reconnect_eligible=eligible,
                reconnect_reason=reason, stop_stage=self._stop_stage)
            self._set_state('stopped')
            self._event('stopped',reason=self._end_reason,resources_released=cleanup_ok,
                        peer_resources_released=self._peer_released,stop_source=source,
                        first_error=first_error,operation=operation,**diagnostics)

    def _serve(self, remote):
        self._phase = 'hello'
        self._read_stage = 'header'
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
        self._last_complete_at = now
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
                if self._stop_requested:
                    self._idr_deadline = self._keyframe_pending = None
                    if stop_deadline is None:
                        self._end_reason = 'user'
                        self._set_state('stopping')
                        self._disable_control('stopped')
                        self._send(12, {'session_id': sid, 'reason': 'user'})
                        stop_deadline = now + 3
                else:
                    self._control_tick()
                if now - last_rx >= 6 or (self._idr_deadline and now >= self._idr_deadline):
                    self._failure_point = 'idr_deadline' if self._idr_deadline and now >= self._idr_deadline else 'inbound_idle'
                    raise NetworkError('timeout')
                if (self._keyframe_pending or self._idr_deadline) and now - self._last_request >= 1:
                    self._request_keyframe(self._keyframe_pending or 'backpressure')
                if stop_deadline and now >= stop_deadline:
                    return
                if not stop_deadline and now - last_ping >= 2:
                    self._ping_sent = (int(now) & 0xffffffff, time.monotonic_ns())
                    self._send(10, {'session_id': sid, 'ping_id': self._ping_sent[0]})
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
                # Input wakes the condition immediately. Timeout remains a safety backstop.
                timeout=.008 if self._auto is not None else .1
                if self._remote_control:
                    timeout=min(timeout,max(.001,self._input_deadline-time.monotonic()))
                self._socket.settimeout(timeout)
                chunk = self._socket.recv(65536)
                if not chunk:
                    self._failure_point = 'peer_eof'
                    self._stop_source = 'local_stop' if stop_deadline or self._quit.is_set() else 'peer_eof'
                    return
            except ControlWake:
                self._io_metrics['control_wakes']+=1
                continue
            except socket.timeout:
                self._rx_polls_expired += 1
                continue
            self._rx_plain_bytes += len(chunk)
            if authenticated and not incoming and header is None:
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
                    self._read_stage = 'body'
                    # Reject forbidden directions/state before accepting a body.
                    if kind not in ((1,) if stage == 'hello' else (3,) if stage == 'auth' else (5, 7, 8, 10, 11, 12, 13, 14, 16)):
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
                self._read_stage = 'header'
                self._rx_messages += 1
                # A coalesced partial next header must not inherit this body's clock.
                read_deadline = last_rx + 5
                obj = None if kind == 8 else decode_json(payload)
                if stage == 'hello':
                    caps = obj.get('control_capabilities')
                    if (obj.get('versions') != ['3.0-AOA-M1'] or obj.get('codecs') != ['h264_annexb']
                            or obj.get('audio') is not False or not isinstance(caps,list)
                            or any(c not in ('aoa_keyboard','aoa_mouse') for c in caps)
                            or len(set(caps))!=len(caps) or obj.get('channel_id')!=self._channel_id):
                        raise NetworkError('version')
                    numbered=type(obj.get('control_v')) is int and obj['control_v']==1
                    self.scan_control = numbered and type(obj.get('scan_control_v')) is int and obj['scan_control_v']==1
                    self._control_caps = caps if numbered and self._bulk.protocol_version>=2 else []
                    instance = valid_uuid(obj['app_instance_id'])
                    app_version = obj['app_version']
                    if not isinstance(app_version, str):
                        raise NetworkError('bad_frame')
                    self._chart_version=2 if type(obj.get('chart_v')) is int and obj['chart_v']==2 else 1
                    self._send(2, dict(version='3.0-AOA-M1', server_id=self._server_id, auth_method='one_time_token',
                                       max_json_bytes=16384, max_video_bytes=4194304, heartbeat_ms=2000, queue_v=1, chart_v=self._chart_version, control_v=1))
                    if not incoming:
                        read_deadline = time.monotonic() + 5
                    stage = 'auth'
                    self._phase = 'auth'
                elif stage == 'auth':
                    if obj.get('app_instance_id') != instance or not self._tokens.consume(obj.get('token')):
                        raise NetworkError('auth')
                    with self._lock:
                        self._peer = NetworkPeer(instance, str(uuid.uuid4()), app_version, remote)
                    self._authenticated = True
                    self._send(4, dict(session_id=self._peer.session_id, control_capabilities=self._control_caps))
                    self._set_state('paired')
                    self._event('paired',control_capabilities=tuple(self._control_caps))
                    authenticated, stage = True, 'active'
                    self._phase = 'paired'
                else:
                    if kind != 8 and kind != 14 and obj.get('session_id') != self._peer.session_id:
                        raise NetworkError('auth')
                    if kind == 10:
                        integer(obj, 'ping_id', 0, 0xffffffff)
                        self._rx_ping += 1
                        self._send(11, dict(session_id=self._peer.session_id,ping_id=obj['ping_id']))
                    elif kind == 11:
                        integer(obj, 'ping_id', 0, 0xffffffff)
                        self._rx_pong += 1
                        if self._ping_sent and self._ping_sent[0] == obj['ping_id']:
                            self._receive_quality(obj)
                            self._io_metrics['ping_rtt_ms'] = (time.monotonic_ns()-self._ping_sent[1])//1000000
                            self._ping_sent = None
                    elif kind in (12, 13):
                        if obj.get('reason') not in ('user', 'projection_revoked', 'locked', 'network', 'error'):
                            raise NetworkError('bad_frame')
                        if kind==13:
                            if stop_deadline is None or self._state!='stopping':
                                raise NetworkError('bad_state')
                            if obj.get('resources_released') is not True:
                                raise NetworkError('bad_frame')
                            self._peer_released = True
                        self._receive_quality(obj)
                        self._end_reason = obj['reason']
                        self._stop_source = 'remote_stop' if kind == 12 else 'local_stop'
                        self._phase = 'remote_stop'
                        self._disable_control('stopped')
                        with self._lock:
                            self._videos.clear()
                        if kind == 12:
                            self._send(13, dict(session_id=self._peer.session_id, reason=obj['reason'], resources_released=not self._cleanup_failed))
                        return
                    elif kind == 14:
                        if obj.get('code') not in ('version','auth','expired','busy','bad_frame','bad_state','limit','unsupported','codec','timeout','internal') or type(obj.get('fatal')) is not bool:
                            raise NetworkError('bad_frame')
                        self._failure_point = 'remote_error'
                        self._end_reason = 'error'
                        self._stop_source = 'remote_error'
                        self._record_error(obj['code'], origin='peer', fatal=obj['fatal'])
                        return
                    elif kind == 16:
                        self._control_state(obj)
                    elif kind == 5:
                        if obj.get('control_capabilities') != self._control_caps or obj.get('accessibility_enabled') is not False or any(type(obj.get(k)) is not bool for k in ('projection_granted', 'accessibility_enabled', 'user_control_enabled')):
                            raise NetworkError('bad_frame')
                        if obj['state'] not in ('paired', 'awaiting_projection', 'starting', 'streaming', 'stopping', 'stopped') or obj['reason'] not in ('none', 'user', 'permission_denied', 'projection_revoked', 'locked', 'accessibility_disabled', 'network', 'codec_error', 'unsupported'):
                            raise NetworkError('bad_frame')
                        self._granted = obj['projection_granted']
                        if not self._granted or (not obj['user_control_enabled'] and self._remote_control):
                            self._disable_control('denied')
                        if not self._granted:
                            with self._lock:
                                self._videos.clear()
                            self._config = None
                            if self._state == 'streaming':
                                self._stop_source = 'remote_stop'
                                self._phase = 'remote_stop'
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
        received_ns = time.perf_counter_ns()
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
        request_now = False
        with self._lock:
            self._video_bytes_received += len(payload)-9
            self._idr_received += int(idr)
            now = time.monotonic()
            if self._idr_deadline is not None and now >= self._idr_deadline:
                self._failure_point = 'idr_deadline'
                raise NetworkError('timeout')
            if idr:
                # Discard only pictures superseded by a validated random access point.
                self._io_metrics['idr_bytes'] = len(payload)-9
                self._io_metrics['drop_superseded'] += len(self._videos)
                self._videos.clear()
                if self._idr_deadline is not None:
                    self._last_idr_ms = max(0, int((now - (self._idr_deadline - 2))*1000))
                    self._io_metrics['idr_ms'] = self._last_idr_ms
            elif self._check_pressure(now, len(payload)-9):
                # Finish parsing this read first. A following IDR cancels the request.
                request_now = self._buffered_bytes < HEADER.size
            accepted = not self._waiting_idr or idr
            if not accepted:
                self._io_metrics['drop_wait_idr'] += 1
            if accepted:
                self._waiting_idr = False
                self._idr_deadline = None
                self._keyframe_pending = None
                self._videos.append((now, EncodedVideo(generation, pts, idr, payload[9:], self._config, received_ns)))
                self._peak_au = max(self._peak_au, len(self._videos))
                self._accepted_count += 1
        if request_now:
            self._request_keyframe('backpressure')
        if accepted:
            self.video_ready.set()
            self._set_state('streaming')
            self._phase = 'streaming'
