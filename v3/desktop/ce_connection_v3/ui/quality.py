"""UI-thread-only counters. No images, identities or unbounded per-frame history."""
from math import ceil, floor


def physical_size(logical,dpr):
    return floor(logical*dpr+.5)  # Qt rounds positive halves up


BUILD = 2106
SCENES = ('未标记','预热','静止','滚动','快速切换','持续运动')
FIELDS = ('request_max_size request_fps request_bps source_w source_h config_w config_h '
          'decoded_w decoded_h content_w content_h window_w window_h physical_w physical_h '
          'draw_w draw_h pixel_view crop_x crop_y scale_x_milli scale_y_milli dpr_milli rx_video_bps overwritten_images '
          'stalls run_stalls run_ms scene_ms scene_stalls').split()
FIELDS += [prefix+metric+'_'+suffix for prefix in ('','run_','scene_') for metric in ('gap','process')
           for suffix in ('count','p95_ms','p99_ms','max_us')]


def geometry(window, pixmap, content, dpr):
    """Qt label is centered, with scaledContents off. An old pixmap may be clipped."""
    w,h = window
    pw,ph = pixmap
    cw,ch = content
    if min(w,h,pw,ph,cw,ch,dpr)<=0:
        return {}
    return dict(window_w=w,window_h=h,dpr_milli=round(dpr*1000),
                physical_w=physical_size(w,dpr),physical_h=physical_size(h,dpr),
                draw_w=physical_size(min(w,pw),dpr),draw_h=physical_size(min(h,ph),dpr),
                scale_x_milli=round(pw*dpr*1000/cw),scale_y_milli=round(ph*dpr*1000/ch))


class Distribution:
    def __init__(self):
        self.bins=[0]*2002
        self.count=self.maximum=self.stalls=0

    def add(self,ns):
        self.bins[min(2001,(ns+999999)//1000000)]+=1
        self.count+=1
        self.maximum=max(ns,self.maximum)
        self.stalls+=int(ns>100_000_000)

    def fields(self,prefix):
        out={prefix+'count':self.count}
        if self.count:
            out[prefix+'max_us']=self.maximum//1000
            ranks=[(99,ceil(self.count*.99)),(95,ceil(self.count*.95))]
            total=0
            for i,n in enumerate(self.bins):
                total+=n
                while ranks and total>=ranks[-1][1]:
                    out[prefix+f'p{ranks.pop()[0]}_ms']=i
                if not ranks:break
        return out


class Quality:
    def __init__(self,settings,start_ns,scene=0):
        self.start=start_ns
        self.latest=dict(quality_build=BUILD, request_max_size=settings.max_size,
                         request_fps=settings.max_fps,request_bps=settings.bit_rate)
        self.run_gap,self.run_process=Distribution(),Distribution()
        self.begin_scene(start_ns,scene)

    def begin_scene(self,now,scene):
        self.scene_start,self.scene=now,scene
        self.previous=None
        self.gap,self.process=Distribution(),Distribution()
        self.scene_gap,self.scene_process=Distribution(),Distribution()

    def present(self,now,received):
        if self.previous is not None and now>=self.previous:
            self.gap.add(now-self.previous)
            self.scene_gap.add(now-self.previous)
            self.run_gap.add(now-self.previous)
        self.previous=now
        if type(received) is int and 0<received<=now:
            self.process.add(now-received)
            self.scene_process.add(now-received)
            self.run_process.add(now-received)

    def snapshot(self,now,reset=False):
        row=dict(self.latest,scene=self.scene,run_ms=max(0,now-self.start)//1000000,
                 scene_ms=max(0,now-self.scene_start)//1000000,scene_stalls=self.scene_gap.stalls,
                 stalls=self.gap.stalls,run_stalls=self.run_gap.stalls)
        for prefix,dist in (('gap_',self.gap),('process_',self.process),
                            ('scene_gap_',self.scene_gap),('scene_process_',self.scene_process),
                            ('run_gap_',self.run_gap),('run_process_',self.run_process)):
            row.update(dist.fields(prefix))
        if reset:
            self.gap,self.process=Distribution(),Distribution()
        return row
