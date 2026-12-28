"""Optional authenticated mobile measurement extension. Ignore unsupported samples."""

LIMITS = {name:2**63-1 for name in (
    'v seq outputs peak_au peak_bytes cfg_initial cfg_format cfg_frames cfg_bytes cfg_sent '
    'drop_superseded drop_overflow drop_wait').split()}
LIMITS.update(v=1, peak_au=3, peak_bytes=8*1024*1024, cfg_initial=1)
for series in ('pts','output','wait','send'):
    for suffix in ('n','sum_us','max_us','over100','p95_ms','p99_ms'):
        LIMITS[series+'_'+suffix] = 2001 if suffix.endswith('_ms') else 2**63-1
PHONE_FIELDS = {'phone_'+key:maximum for key,maximum in LIMITS.items()}
PHONE_FIELDS['phone_age_ms'] = 2**63-1
PRESSURE = dict(v=1, **dict.fromkeys(('frames','bytes','age','stale'),2**63-1))
PHONE_FIELDS.update({'phone_bp_'+key:value for key,value in PRESSURE.items()})
PHONE_FIELDS['phone_peak_au'] = 5
PHONE_FIELDS.update(chart_v=2,chart_id=2**63-1,chart_step=12,chart_ms=126000)


def chart_fields(data):
    if type(data) is not dict or data.keys()!={'v','id','step','ms'}:
        return {}
    if any(type(n) is not int or not 0<=n<=PHONE_FIELDS['chart_'+k] for k,n in data.items()):
        return {}
    ms=data['ms']
    step=0 if ms<6000 else 1+(ms-6000)//12000
    cancel=12 if data['v']==2 else 6
    if data['v'] not in (1,2) or ms>(126000 if cancel==12 else 54000) or not data['id'] or data['step'] not in (step,cancel):
        return {}
    return {'chart_'+k:n for k,n in data.items()}
SYNC = dict.fromkeys(('local','early','retry','auto'),2**63-1)
SYNC['v']=1
for series in ('wait','response','recover'):
    SYNC.update({series+'_'+key:2**63-1 for key in ('n','sum_us','max_us')})
PHONE_FIELDS.update({'phone_sync_'+key:value for key,value in SYNC.items()})


def parse_phone_quality(data,previous=None,pressure=None,sync=None):
    if type(data) is not dict or data.keys()!=LIMITS.keys():
        return None
    extra={}
    if pressure is not None:
        if type(pressure) is not dict or pressure.keys()!=PRESSURE.keys() or pressure['v']!=1:
            return None
        for key,bound in PRESSURE.items():
            name='phone_bp_'+key
            if type(pressure[key]) is not int or not (previous or {}).get(name,0)<=pressure[key]<=bound:
                return None
            extra[name]=pressure[key]
        if not pressure['age']<=pressure['stale']<=5*pressure['age']:
            return None
    elif previous and 'phone_bp_v' in previous:
        return None
    limits=dict(LIMITS,peak_au=5) if extra else LIMITS
    if sync is not None:
        if not extra or type(sync) is not dict or sync.keys()!=SYNC.keys() or sync['v']!=1:
            return None
        for key,bound in SYNC.items():
            name='phone_sync_'+key
            if type(sync[key]) is not int or not (previous or {}).get(name,0)<=sync[key]<=bound:
                return None
            extra[name]=sync[key]
        for key in ('wait_','response_','recover_'):
            n,total,peak=sync[key+'n'],sync[key+'sum_us'],sync[key+'max_us']
            if not peak<=total<=n*peak:
                return None
        if (not 0<=sync['wait_n']-sync['response_n']<=1 or sync['retry']>sync['wait_n']
                or sync['response_max_us']>=2_000_000
                or not 0<=sync['local']-sync['recover_n']<=1
                or sync['early']>min(sync['local'],sync['wait_n'])
                or sync['local']!=pressure['frames']+pressure['bytes']+pressure['age']):
            return None
    elif previous and 'phone_sync_v' in previous:
        return None
    if any(type(data[k]) is not int or not 0<=data[k]<=bound for k,bound in limits.items()):
        return None
    if data['v']!=1 or data['seq']<=0:
        return None
    if previous:
        if data['seq']<=previous['phone_seq']:
            return None
        for key,value in data.items():
            if not key.endswith(('_p95_ms','_p99_ms')) and value<previous['phone_'+key]:
                return None
    if (data['pts_n']!=max(0,data['outputs']-1) or data['output_n']!=data['pts_n']
            or data['wait_n']!=data['send_n'] or data['send_n']>data['outputs']):
        return None
    for key in ('pts_','output_','wait_','send_'):
        n,total,peak=data[key+'n'],data[key+'sum_us'],data[key+'max_us']
        if (data[key+'over100']>n or not peak<=total<=n*peak
                or not data[key+'p95_ms']<=data[key+'p99_ms']<=(peak+999)//1000):
            return None
    return {'phone_'+key:value for key,value in data.items()} | extra
