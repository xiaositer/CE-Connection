"""Live v3 benchmark. No app discovery, screenshots, UI dumps or raw log export."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
ADB = ROOT / "android/.tools/android-sdk/platform-tools/adb.exe"
RUNTIME = ROOT / "v3/.runtime"
CHART = 'com.ceconnection.aoa/.QualityChartActivity'
PHONE = 'com.android.contacts/.DialtactsActivityAlias'
MESSAGES = 'com.android.mms/.ui.ConversationList'
APPS = {
    PHONE: ('phone','-a android.intent.action.DIAL'),
    MESSAGES: ('messages','-a android.intent.action.MAIN -c android.intent.category.APP_MESSAGING'),
}
PROFILE = 'request_max_size request_fps request_bps source_w source_h config_w config_h decoded_w decoded_h'.split()
COUNTERS = ('frames_received presented video_bytes_received backpressure_events run_stalls '
            'idr_requests idr_received bp_frames bp_bytes bp_age phone_seq phone_outputs '
            'phone_bp_frames phone_bp_bytes phone_bp_age phone_drop_wait phone_drop_overflow '
            'phone_sync_auto phone_sync_local phone_sync_early phone_sync_retry '
            'phone_sync_wait_n phone_sync_wait_sum_us phone_sync_response_n phone_sync_response_sum_us '
            'phone_sync_recover_n phone_sync_recover_sum_us phone_send_n phone_send_sum_us '
            'phone_wait_n phone_wait_sum_us rx_pong').split()


class Stop(Exception):
    """Only fixed, public status codes."""


def clock():
    return time.monotonic_ns() // 1_000_000


def check(condition, code):
    if not condition:
        raise Stop(code)


class Tail:
    def __init__(self, path):
        self.path = path
        stat = path.stat()
        self.identity, self.offset = stat.st_ino, stat.st_size
        self.partial = b''
        if self.offset:
            with path.open('rb') as f:
                f.seek(self.offset-1)
                check(f.read(1) == b'\n', 'partial_start')

    def poll(self):
        # Never hold a handle across polls: the Windows writer renames on rotation.
        files = []
        for suffix in ('.2','.1',''):
            path = self.path.with_name(self.path.name+suffix)
            try:
                info = path.stat()
            except FileNotFoundError:
                if not suffix:
                    return []
                continue
            files.append((path,info.st_ino,info.st_size))
        index = next((i for i,f in enumerate(files) if f[1] == self.identity),None)
        check(index is not None, 'rotation_gap')
        rows = []
        for path,identity,size in files[index:]:
            if identity != self.identity:
                check(not self.partial, 'partial_rotation')
                self.identity,self.offset = identity,0
            check(self.offset <= size <= 1024*1024, 'log_size')
            if size == self.offset:
                continue
            with path.open('rb') as f:
                f.seek(self.offset)
                block = f.read(size-self.offset)
            check(path.stat().st_ino == identity and len(block)==size-self.offset,'rotation_race')
            self.offset = size
            lines = (self.partial+block).split(b'\n')
            self.partial = lines.pop()
            for line in lines:
                check(len(line)<=32768,'line_size')
                row=json.loads(line)
                check(type(row) is dict and row.get('kind')=='sample','session_event')
                rows.append(row)
        return rows


class Stream:
    def __init__(self, path, mbps, fps):
        self.tail = Tail(path)
        self.start = self.pong_at = self.seq_at = clock()
        self.target = (1920,fps,mbps*1_000_000)
        self.last = None
        self.ready = False

    def poll(self):
        rows = self.tail.poll()
        check(len(rows)<=4,'log_backlog')
        for row in rows:
            previous = self.last
            keys=PROFILE+COUNTERS+['t_ms','run_ms','quality_build','authenticated','phone_age_ms','last_complete_age_ms']
            check(all(type(row.get(k)) is int and 0<=row[k]<2**63 for k in keys),'missing_metric')
            t=row['t_ms']
            check(self.start<=t<=clock()+10 and clock()-t<3000,'old_log')
            check(row['quality_build']==2107 and row['authenticated']==1,'not_live')
            check(tuple(row[k] for k in PROFILE[:3])==self.target,'profile_mismatch')
            check(row['phone_age_ms']<5000 and row['last_complete_age_ms']<4500,'heartbeat')
            if previous:
                check(0<t-previous['t_ms']<3000 and
                      abs((t-row['run_ms'])-self.origin)<50,'session_changed')
                check(all(row[k]==previous[k] for k in PROFILE),'size_changed')
                check(all(row[k]>=previous[k] for k in COUNTERS),'counter_reset')
                if row['rx_pong']>previous['rx_pong']:
                    self.pong_at=t
                if row['phone_seq']>previous['phone_seq']:
                    self.seq_at=t
                self.ready = min(self.pong_at,self.seq_at)>self.start
            else:
                self.origin=t-row['run_ms']
            self.last=row
        now=clock()
        check(now-(self.last['t_ms'] if self.last else self.start)<3000,'log_stalled')
        check(now-min(self.pong_at,self.seq_at)<5500,'heartbeat_stalled')
        return rows


def adb(*args):
    p=subprocess.run([str(ADB),*args],timeout=4,stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    check(p.returncode==0 and len(p.stdout)<8192,'adb_failed')
    return p.stdout.decode('utf8','replace').strip()


def unique():
    lines=adb('devices','-l').splitlines()
    check(len(lines)==2 and lines[0].startswith('List of devices attached'),'device_count')
    parts=lines[1].split()
    check(len(parts)>=2 and parts[1]=='device' and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}',parts[0])
          and not parts[0].startswith('emulator-') and '_adb-tls-' not in parts[0],'not_usb_authorized')
    return parts[0]


class Device:
    def __init__(self):
        self.serial=unique()
        size=self.shell('wm size')
        matches=re.findall(r'^(?:Physical|Override) size: (\d+)x(\d+)$',size,re.M)
        check(matches,'screen_size')
        self.w,self.h=map(int,matches[-1])
        check(480<=self.w<self.h<=8192,'portrait_required')

    def shell(self,command):
        check(unique()==self.serial,'device_changed')
        return adb('-s',self.serial,'shell',command)

    def guard(self,component=CHART,direction=0,launch=None):
        # Only constants and validated integers enter this command. Keep diagnostics on-device.
        check(component in (CHART,PHONE,MESSAGES),'unexpected_target')
        names=[component]
        if component==PHONE:
            names.append('com.android.contacts/com.customize.contacts.activities.ContactsTabActivity')
        pattern='('+'|'.join(n.replace('.',r'\.') for n in names)+')'
        command=(
            "a=$(dumpsys activity activities | grep -E '^[[:space:]]*(topResumedActivity|mResumedActivity)[:=]'); "
            "w=$(dumpsys window | grep -E '^[[:space:]]*mCurrentFocus='); "
            "test \"$(echo \"$a\" | wc -l)\" -eq 1 && test \"$(echo \"$w\" | wc -l)\" -eq 1 && "
            f"echo \"$a\" | grep -Eq '[:=][[:space:]]*ActivityRecord[{{][0-9a-f]+ u0 {pattern}([ }}]|$)' && "
            f"echo \"$w\" | grep -Eq '=Window[{{][0-9a-f]+ u0 {pattern}[}}][[:space:]]*$' && ")
        if launch:
            check(launch in APPS and not direction,'unexpected_target')
            command+=f'am start --user 0 -W {APPS[launch][1]} -n {launch} >/dev/null 2>&1 && '
        elif direction:
            x=self.w//2
            y1,y2=self.h*68//100,self.h*41//100
            if direction<0:
                y1,y2=y2,y1
            command+=f'input -d 0 swipe {x} {y1} {x} {y2} 370 && '
        check(self.shell(command+'echo OK; true')=='OK','focus_or_input')

    def installed(self,component):
        package=component.split('/')[0]
        return self.shell(f'pm list packages -s --user 0 {package} | grep -Fx package:{package}; true')=='package:'+package


def summarize(rows,stage,number,swipes):
    first,last=rows[0],rows[-1]
    duration=last['t_ms']-first['t_ms']
    delta={k:last[k]-first[k] for k in COUNTERS}
    gaps=[r.get('gap_max_us') for r in rows[1:] if type(r.get('gap_max_us')) is int]
    return dict(stage=stage,round=number,ms=duration,samples=len(rows)-1,swipes=swipes,
                profile={k:last[k] for k in PROFILE},delta=delta,
                receive_fps=round(delta['frames_received']*1000/duration,2),
                present_fps=round(delta['presented']*1000/duration,2),
                receive_mbps=round(delta['video_bytes_received']*.008/duration,3),
                longest_gap_us=max(gaps,default=None),phone_age_ms=last['phone_age_ms'])


def phase(stream,device,stage,number,seconds,component=CHART):
    rows=[stream.last]
    start=rows[0]['t_ms']
    due=start
    swipes=0
    while rows[-1]['t_ms']<start+seconds*1000:
        check(clock()-start<seconds*1000+5000,'stage_timeout')
        if clock()>=due:
            rows.extend(stream.poll())
            if rows[-1]['t_ms']>=start+seconds*1000:
                break
            direction=0
            if stage not in ('still','warmup') and swipes<8 and clock()<start+seconds*1000-850:
                direction=1 if swipes%2==0 else -1
            device.guard(component,direction)
            swipes+=int(bool(direction))
            due+=1400 if direction else 1000
            due=max(due,clock()+120)
        time.sleep(.1)
        rows.extend(stream.poll())
    if stage not in ('still','warmup'):
        check(swipes==8,'insufficient_swipes')
    device.guard(component)
    return summarize(rows,stage,number,swipes)


def run(args,emit):
    device=Device()
    device.guard()
    stream=Stream(RUNTIME/'monitor/aoa.jsonl',args.mbps,args.fps)
    while not stream.ready:
        stream.poll()
        check(clock()-stream.start<7500,'wait_timeout')
        time.sleep(.12)
    emit(phase(stream,device,'warmup',0,6))
    for n in range(1,1+(1 if args.smoke else args.rounds)):
        emit(phase(stream,device,'still',n,12))
        emit(phase(stream,device,'scroll',n,12))
    if args.apps:
        previous=CHART
        for component,(stage,_) in APPS.items():
            if not device.installed(component):
                emit(dict(stage=stage,status='skipped',reason='system_package_unverified'))
                continue
            stream.poll()
            device.guard(previous,launch=component)
            time.sleep(.8)
            try:
                device.guard(component)
            except Stop as exc:
                if str(exc)=='focus_or_input':
                    emit(dict(stage=stage,status='skipped',reason='list_unverified'))
                raise
            stream.poll()
            emit(phase(stream,device,stage,1,12,component))
            previous=component


def main():
    parser=argparse.ArgumentParser(description='先投屏并手动打开清晰度测试图，保持全屏竖屏，Ctrl+C 停止')
    parser.add_argument('--mbps',type=int,choices=(4,8,12,16,20),required=True)
    parser.add_argument('--fps',type=int,choices=(30,60),default=60)
    parser.add_argument('--rounds',type=int,choices=range(1,6),default=2)
    parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--apps',action='store_true',help='图页后追加已核实的系统电话及信息列表')
    args=parser.parse_args()
    folder=RUNTIME/'benchmark'
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/f'{args.mbps}m-{time.time_ns()}.jsonl'
    with path.open('x',encoding='utf8') as out:
        def emit(row):
            line=json.dumps(row,ensure_ascii=False)
            print(line,file=out,flush=True)
            print(line,flush=True)
        emit(dict(status='starting',limits='手机约2秒快照，跨段有误差；仅统计完成的呈现间隔，非端到端延迟'))
        try:
            run(args,emit)
        except (KeyboardInterrupt,Exception) as error:
            reason=str(error) if isinstance(error,Stop) else 'interrupted' if isinstance(error,KeyboardInterrupt) else 'io_or_format'
            emit(dict(status='aborted',reason=reason))
            return 1
        emit(dict(status='complete'))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
