"""One bounded run per monitor. Input is already numeric and allowlisted."""
PROFILE = 'request_max_size request_fps request_bps config_w config_h decoded_w decoded_h'.split()
COUNTERS = ('presented frames_received video_bytes_received run_stalls backpressure_events '
            'idr_requests idr_received phone_bp_frames phone_bp_bytes phone_bp_age '
            'phone_drop_wait phone_sync_local phone_sync_early phone_sync_retry phone_sync_auto '
            'phone_sync_recover_n phone_sync_recover_sum_us phone_sync_wait_sum_us phone_sync_wait_n '
            'phone_sync_response_n phone_sync_response_sum_us phone_seq rx_pong '
            'phone_outputs phone_send_n phone_send_sum_us phone_wait_n phone_wait_sum_us phone_drop_overflow').split()


class ChartReport:
    def __init__(self):
        self.number=0
        self.active=False
        self.end_ms=0

    def finish(self,status='incomplete'):
        if not self.active:return None
        self.active=False
        return dict(run=self.number,status=status,profile=self.profile,phases=self.phases,
                    quality_build=self.build,chart_v=self.version,end_ms=self.end_ms,
                    limits='同阶段首末新快照间；手机心跳约2秒，桌面采样约1秒。跨阶段呈现间隔可能夸大卡顿。')

    def close_step(self):
        start,end=self.first,self.fresh
        dt=end['t_ms']-start['t_ms']
        minimum=1200 if self.step==0 else 6000
        if dt < minimum or end['chart_ms']-start['chart_ms']<minimum:
            return False
        delta={k:end[k]-start[k] for k in COUNTERS}
        n=len(self.stages)
        self.phases.append(dict(step=self.step,round=(self.step+n-1)//n,
            stage=self.stages[(self.step-1)%n] if self.step else 'warmup',
            ms=dt,first_ms=start['chart_ms'],last_ms=end['chart_ms'],delta=delta,
            present_fps=round(delta['presented']*1000/dt,2),
            receive_fps=round(delta['frames_received']*1000/dt,2),
            receive_mbps=round(delta['video_bytes_received']*.008/dt,3),
            longest_gap_us=self.peak))
        return True

    def accept(self,row):
        self.end_ms=row['t_ms']
        if (row['kind']!='sample' or row.get('chart_v') not in (1,2)
                or not all(k in row for k in ('chart_id','chart_step','chart_ms','quality_build'))):
            return self.finish()
        number=row['chart_id']
        if number<self.number:return self.finish()
        prior=None
        if number>self.number:
            prior=self.finish()
            self.number=number
            self.active=True
            self.phases=[]
            self.build=row['quality_build']
            self.version=row['chart_v']
            self.stages=('still','scroll') if self.version==1 else ('still','scroll','fast','variable','extreme')
            self.profile={k:row.get(k) for k in PROFILE}
            self.step=-1
            self.last=None
            self.pong=row['t_ms']
        if not self.active:return prior
        step=row['chart_step']
        if row['chart_v']!=self.version:return self.finish()
        if step==2+2*len(self.stages):return self.finish('cancelled')
        if (row.get('authenticated')!=1 or row.get('phone_age_ms',9999)>4500
                or any(k not in row for k in COUNTERS+PROFILE)
                or any(row[k]!=self.profile[k] for k in PROFILE)):
            return self.finish()
        if self.last:
            if row['rx_pong']>self.last['rx_pong']:self.pong=row['t_ms']
            if (not 0<=row['t_ms']-self.last['t_ms']<2800 or row['t_ms']-self.pong>5000
                    or row.get('run_ms',0)<self.last.get('run_ms',0)
                    or row['chart_ms']-self.fresh['chart_ms']>4500
                    or row['t_ms']-self.fresh['t_ms']>5000
                    or (step!=self.step and row['phone_seq']==self.last['phone_seq'])
                    or any(row[k]<self.last[k] for k in COUNTERS+['chart_ms'])
                    or abs(row['t_ms']-row['chart_ms']-self.origin)>3200):
                return self.finish()
        else:
            self.origin=row['t_ms']-row['chart_ms']
        if step!=self.step:
            if step!=self.step+1 or (self.last and not self.close_step()):
                return self.finish()
            if step==1+2*len(self.stages):return self.finish('complete')
            self.step=step
            self.first=self.fresh=row
            self.peak=self.pending_peak=0
        else:
            self.pending_peak=max(self.pending_peak,row.get('gap_max_us',0))
            if row['phone_seq']>self.last['phone_seq']:
                self.fresh=row
                self.peak=self.pending_peak
        self.last=row
        return prior
