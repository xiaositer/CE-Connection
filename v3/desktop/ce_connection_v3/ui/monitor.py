"""Bounded local numeric diagnostics. Only sanitized bytes enter the writer queue."""
from pathlib import Path
import json
import queue
import threading
import time
from .quality import BUILD, FIELDS, SCENES
from ..aoa.phone_quality import PHONE_FIELDS
from ..aoa.touch_diagnostics import TOUCH_COUNTERS, phone_diagnostics
from .chart_report import ChartReport


COUNTS = ('rx_messages tx_messages rx_plain_bytes rx_polls_expired last_message_type '
          'configs frames_received frames_accepted pending_bytes buffered_bytes rx_ping '
          'rx_pong tx_ping tx_pong last_complete_age_ms write_kind').split()
COUNTS += 'wheel_started wheel_completed wheel_cancelled wheel_edge_skip'.split()
COUNTS += 'wheel_steps_merged wheel_distance_milli wheel_effective_milli'.split()
COUNTS += [f'stage_{stage}_{prefix}{metric}'
           for stage in ('decode','convert','ui_wait','present')
           for prefix in ('','win_') for metric in ('n','sum_us','max_us')]
COUNTS += ('wheel_cancel_reverse wheel_cancel_pointer wheel_cancel_input wheel_cancel_release '
           'wheel_steps_requested wheel_steps_limited wheel_steps_discarded').split()
METRICS = ('epoch generation video_bytes_received backpressure_events idr_requests '
           'idr_received queued_au queued_bytes waiting_idr presented queue_ms idr_ms '
           'peak_au decoded_mfps presented_mfps received_mfps decode_us convert_us present_us').split()
COUNTS += 'control_depth control_wait_ms ping_rtt_ms idr_bytes drop_superseded drop_overflow drop_wait_idr tls_in_bytes tls_out_bytes'.split()
COUNTS += 'control_wait_count control_wait_total_ms control_wait_max_ms control_depth_peak control_merged keyboard_wait_count keyboard_wait_max_ms'.split()
COUNTS += list(TOUCH_COUNTERS)
COUNTS += 'touch_sent touch_wait_count touch_wait_total_us touch_wait_max_us touch_failed'.split()
COUNTS += 'control_requests control_grants control_releases control_expired control_stale control_overflow'.split()
COUNTS += 'control_wakes control_wait_total_us control_wait_max_us move_sent move_gap_count move_gap_total_us move_gap_max_us'.split()
COUNTS += 'bp_frames bp_bytes bp_age bp_stale'.split()
COUNTS += ['usb_'+direction+'_'+field for direction in ('read', 'write')
           for field in ('last_us','peak_us','busy_ms','ok_age_ms')]
COUNTS += ['cipher_bytes','cipher_peak_bytes','cipher_stalls','drain_bytes','drain_ms','drain_quiet']
USB_STATUS = ('idle','busy','ok','poll','empty','timeout','error')
ENUMS = {
    'usb_read_status': USB_STATUS,
    'usb_write_status': USB_STATUS,
    'read_stage': ('none','header','body'),
    'failure_point': ('none','auth_deadline','read_deadline','idr_deadline','inbound_idle',
        'peer_eof','remote_error','config_state','config_same_generation_changed','video_state',
        'frame_flags','idr_flag_mismatch','pts_regression','usb_write','protocol_write'),
    'phase': ('tls_handshake','hello','auth','paired','awaiting_projection','remote_stop',
        'video_config','video_frame','waiting_idr','streaming'),
    'origin': ('local_validation','peer'),
    'operation': ('usb_open','reconnect_drain','awaiting_app','tls_handshake','protocol'),
    'reason': ('network','user','error','locked','projection_revoked'),
    'stop_source': ('local_stop','remote_stop','remote_error','peer_eof','local_error'),
    'reconnect_reason': ('not_evaluated','none','not_opened','no_identity','cleanup_failed',
        'error','tls_received','not_scan_cancel'),
    'stop_stage': ('usb_open','reconnect_drain','awaiting_scan','tls_handshake','protocol'),
}


def safe_fields(data, codes=()):
    allowed = dict(ENUMS, code=codes, first_error=(*codes,'none'))
    fields = {key:data[key] for key, values in allowed.items()
              if type(data.get(key)) is str and data[key] in values}
    if type(data.get('quality_build')) is int and data['quality_build']==BUILD:
        fields['quality_build']=BUILD
    if type(data.get('scene')) is int and 0<=data['scene']<len(SCENES):
        fields['scene']=data['scene']
    for key in COUNTS + METRICS + FIELDS:
        value = data.get(key)
        maximum = 255 if key in ('last_message_type','write_kind') else 2**63-1
        if type(value) is int and 0 <= value <= maximum:
            fields[key] = value
    for key,bound in PHONE_FIELDS.items():
        value=data.get(key)
        if type(value) is int and 0<=value<=bound:
            fields[key]=value
    for key,bound in (('control_stage',11),('hid_result',3),('hid_steps',5),('hid_step',4),('hid_cause',15)):
        value=data.get(key)
        if type(value) is int and 0<=value<=bound:fields[key]=value
    if type(data.get('touch_v')) is int and data['touch_v']==1:
        fields['touch_v']=1
        if type(data.get('touch_profile')) is int and data['touch_profile'] in (1,2):
            fields['touch_profile']=data['touch_profile']
        diag=phone_diagnostics(data.get('touch_diag'))
        if diag is not None:
            fields['touch_diag']=diag
            if type(data.get('touch_diag_pair')) is int and data['touch_diag_pair'] in (0,1):
                fields['touch_diag_pair']=data['touch_diag_pair']
        errors=data.get('hid_error_bp')
        if (type(errors) in (list,tuple) and len(errors)==5
                and all(type(n) is int and -1<=n<=10000 for n in errors)):
            fields['hid_error_bp']=list(errors)
    for key,bound in (('hid_items',15),('hid_ms',60000)):
        values=data.get(key)
        if (type(values) in (list,tuple) and len(values)==5
                and all(type(n) is int and 0<=n<=bound for n in values)):
            fields[key]=list(values)
    for key in ('resources_released', 'peer_resources_released',
                'accessory_verified', 'authenticated', 'reconnect_eligible'):
        value = data.get(key)
        if type(value) is bool:
            fields[key] = int(value)
    return fields


class Monitor:
    def __init__(self, codes, directory=None, limit=1024*1024):
        self.path = (directory or Path(__file__).resolve().parents[3]/'.runtime'/'monitor')/'aoa.jsonl'
        self.codes = frozenset(codes)
        self.limit = limit
        self.pending = queue.Queue(maxsize=64)
        self.chart=ChartReport()
        self.epoch=0
        self.failed = False
        self.thread = threading.Thread(target=self._write, daemon=True, name='aoa-monitor')
        self.thread.start()

    def _push(self, item):
        try:
            self.pending.put_nowait(item)
        except queue.Full:
            try:
                self.pending.get_nowait()
            except queue.Empty:
                pass
            self.pending.put_nowait(item)

    def record(self, kind, data):
        if type(kind) is not str or kind not in ('sample','error','stopped','segment','hid_test','hid_progress','hid_control','touch_diag_start','touch_diag'):
            return
        row = dict(kind=kind,t_ms=time.monotonic_ns()//1_000_000,**safe_fields(data,self.codes))
        line=(json.dumps(row,separators=(',',':'))+'\n').encode('ascii')
        self._push((line,kind in ('stopped','segment') and 'quality_build' in row,self.epoch))
        if kind=='stopped':self.epoch+=1

    def new_session(self):
        self.epoch+=1

    def close(self):
        self._push(None)
        self.thread.join(.5)

    def _write(self):
        path = self.path
        try:
            path.parent.mkdir(parents=True,exist_ok=True)
            epoch=None
            while True:
                try:
                    item=self.pending.get(timeout=5)
                except queue.Empty:
                    self._report(self.chart.finish())
                    continue
                if item is None:break
                line,summary,session=item
                if epoch!=session:
                    self._report(self.chart.finish())
                    self.chart=ChartReport()
                    epoch=session
                row=json.loads(line)
                try:
                    if row['kind'] not in ('hid_test','hid_progress','hid_control','touch_diag_start','touch_diag'):self._report(self.chart.accept(row))
                except (KeyError,TypeError,ValueError,ArithmeticError,AttributeError,IndexError):
                    self.failed=True
                    self.chart=ChartReport()
                if summary:
                    archive=path.with_name('quality.jsonl')
                    try:
                        if archive.exists() and archive.stat().st_size+len(line)>256*1024:
                            archive.replace(archive.with_suffix('.jsonl.1'))
                        with archive.open('ab') as out:
                            out.write(line)
                    except OSError:
                        self.failed=True
                if path.exists() and path.stat().st_size + len(line) > self.limit:
                    backup = path.with_suffix('.jsonl.1')
                    if backup.exists():
                        backup.replace(path.with_suffix('.jsonl.2'))
                    path.replace(backup)
                with path.open('ab') as out:
                    out.write(line)
        except OSError:
            self.failed = True
        finally:
            self._report(self.chart.finish())

    def _report(self,result):
        if result is None:return
        path=self.path.with_name('chart.jsonl')
        try:
            line=(json.dumps(result,ensure_ascii=False)+'\n').encode('utf8')
            if path.exists() and path.stat().st_size+len(line)>256*1024:
                path.replace(path.with_suffix('.jsonl.1'))
            with path.open('ab') as out:out.write(line)
        except OSError:
            self.failed=True
