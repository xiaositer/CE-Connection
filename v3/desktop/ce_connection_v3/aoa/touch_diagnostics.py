"""Whitelisted, aggregate-only touch diagnostics. No control decisions."""
TOUCH_COUNTERS = tuple(
    f'touch_{phase}_{metric}'
    for phase in ('down','move','up')
    for metric in ('queued','sent','wait_total_us','wait_max_us','send_total_us','send_max_us')
) + ('touch_move_merged',)

PHONE_LIMITS = dict.fromkeys((
    'screen mouse other down move up cancel external virtual devices hover button '
    'drag hold lag_ms span_x span_y source_error'
).split(), (0,65535))
PHONE_LIMITS.update(v=(1,1),manual=(0,1),max_bp=(-1,10000))


def phone_diagnostics(data):
    if type(data) is not dict or data.keys()!=PHONE_LIMITS.keys():
        return None
    if any(type(data[k]) is not int or not low<=data[k]<=high
           for k,(low,high) in PHONE_LIMITS.items()):
        return None
    return {k:data[k] for k in PHONE_LIMITS}
