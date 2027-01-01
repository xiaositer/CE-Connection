"""Summarize local HID evidence without printing input, identifiers or raw records."""
import json
from pathlib import Path

STEPS = ("左 Shift", "移动", "单击", "拖动", "滚轮")
POINTS = ("中心","左上","右上","左下","右下")
CAUSES = ("完成", "用户取消", "失焦", "撤权", "挑战超时", "无外接键盘",
          "无外接鼠标", "外接触摸源", "未收到预期事件", "坐标异常",
          "意外事件", "信号异常", "心跳中断", "未测",
          "跳过（未见安全指针）", "跳过（指针靠近边缘）")


def valid_array(values, maximum):
    return (isinstance(values, list) and len(values) == len(STEPS)
            and all(type(v) is int and 0 <= v <= maximum for v in values))


def summary(lines):
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            return "监控记录不完整，无法判定。"
        if not isinstance(row, dict):
            return "监控记录格式异常，无法判定。"
        if rows and rows[-1].get("kind") == "stopped":
            rows.clear()
        rows.append(row)
    if not rows or rows[-1].get("kind") != "stopped":
        return "当前日志末尾没有停止记录，无法判定。"
    last = rows[-1]
    end, duration = last.get("t_ms"), last.get("run_ms")
    if not all(type(v) is int and v >= 0 for v in (end, duration)):
        return "缺少会话时间，无法判定。"
    samples = [r for r in rows if type(r.get("t_ms")) is int
               and end - duration <= r["t_ms"] <= end]
    waits = [r["control_wait_ms"] for r in samples if type(r.get("control_wait_ms")) is int]
    output = ["当前日志末次停止记录，限可见时间段"]
    if waits:
        output.append(f"控制排队采样最大值 {max(waits)} ms（非端到端延迟）")
    depths = [r["control_depth"] for r in samples if type(r.get("control_depth")) is int]
    if depths:
        output.append(f"控制队列采样最大深度 {max(depths)} 条")
    for row in reversed(samples):
        keys = ("control_wait_count", "control_wait_total_ms", "control_wait_max_ms",
                "control_depth_peak", "control_merged")
        if all(type(row.get(k)) is int and row[k] >= 0 for k in keys):
            count, total, peak, depth, merged = (row[k] for k in keys)
            mean = f"{total/count:.1f} ms" if count else "无数据"
            if count and type(row.get("control_wait_total_us")) is int and row["control_wait_total_us"]>=0:
                mean=f"{row['control_wait_total_us']/count/1000:.3f} ms"
            if type(row.get("control_wait_max_us")) is int and row["control_wait_max_us"]>=0:
                peak=f"{row['control_wait_max_us']/1000:.3f}"
            output.append(f"控制排队累计 {count} 条，平均 {mean}，最长 {peak} ms，"
                          f"峰值深度 {depth} 条，合并 {merged} 次")
            break
    for row in reversed(samples):
        keys=("control_wakes","move_sent","move_gap_count","move_gap_total_us","move_gap_max_us")
        if all(type(row.get(k)) is int and row[k]>=0 for k in keys):
            wakes,sent,n,total,peak=(row[k] for k in keys)
            gap=f"平均 {total/n/1000:.3f} ms，最长 {peak/1000:.3f} ms" if n else "无连续移动样本"
            output.append(f"等待唤醒 {wakes} 次，移动报告 {sent} 份，发送间隔（≤50 ms）{gap}")
            break
    for row in reversed(samples):
        n, delay = row.get("keyboard_wait_count"), row.get("keyboard_wait_max_ms")
        if type(n) is int and n >= 0 and type(delay) is int and delay >= 0:
            output.append(f"键盘 {n} 条，最长排队 {delay} ms" if n
                          else "键盘 0 条，无排队样本")
            break
    else:
        output.append("缺少键盘独立排队统计（旧版或记录不完整）")
    progress = None
    i = 0
    for row in samples:
        if row.get("kind") == "hid_progress":
            step = row.get("hid_step")
            if type(step) is int and 0 <= step < len(STEPS):
                progress = (POINTS if row.get("touch_v")==1 else STEPS)[step]
            continue
        if row.get("kind") != "hid_test":
            continue
        i += 1
        progress = None
        result, steps = row.get("hid_result"), row.get("hid_steps")
        cause = row.get("hid_cause")
        items, times = row.get("hid_items"), row.get("hid_ms")
        touch = row.get("touch_v") == 1
        errors = row.get("hid_error_bp")
        detailed = "hid_items" in row or "hid_ms" in row
        if (type(result) is not int or type(steps) is not int or not 0 <= steps <= 5
                or (errors is not None and (not touch or not isinstance(errors,list)
                    or len(errors)!=5 or not all(type(e) is int and -1<=e<=10000 for e in errors)))
                or (touch and result==1 and (not detailed or not errors or not all(0<=e<=300 for e in errors)))
                or result not in (1, 2, 3) or (result == 1 and steps != 5)
                or (detailed and (not valid_array(items, len(CAUSES)-1)
                    or not valid_array(times, 60000) or steps != items.count(0)))
                or ("hid_cause" in row and (type(cause) is not int
                    or cause == 13 or not 0 <= cause < len(CAUSES)
                    or (result == 1) != (cause == 0)))):
            output.append(f"回执 {i} 格式异常，无法判定。")
            continue
        status = {1: "通过", 2: "取消", 3: "失败"}[result]
        reason = f"，{CAUSES[cause]}" if cause else ""
        output.append(f"回执 {i}：{status}，通过 {steps}/5{reason}")
        if detailed:
            for idx,(label, code, ms) in enumerate(zip(POINTS if touch else STEPS, items, times)):
                detail = ""
                if touch:
                    detail = f"，偏差 {errors[idx]/100:.2f}%" if errors and errors[idx]>=0 else "，偏差未测"
                output.append(f"  {label}：{CAUSES[code]}，{ms} ms{detail}")
    if progress:
        output.append(f"末次进度为{progress}，未见后续结果，无法判定。")
    elif not i:
        if any(row.get("kind")=="touch_diag" for row in samples):
            output.append("有专页诊断记录，未见五项测试结果。")
        else:
            output.append("没有 HID 回执，无法判定手机是否收到输入。")
    return "\n".join(output)


PHASES = ("down", "move", "up")
PHONE_FIELDS = (
    ("触屏 / 鼠标 / 其他", "screen mouse other"),
    ("外接 / 虚拟 / 设备", "external virtual devices"),
    ("轴跨度 X / Y", "span_x span_y"),
    ("按下 / 移动 / 抬起 / 取消", "down move up cancel"),
    ("悬停 / 按钮", "hover button"),
    ("拖动 / 长按", "drag hold"),
    ("来源异常", "source_error"),
    ("最大分发延时 ms", "lag_ms"),
)


def counter(row, key):
    value = row.get(key)
    return value if type(value) is int and 0 <= value <= 2**63-1 else None


def joined(values):
    return " / ".join("未测" if value is None else str(value) for value in values)


def diagnostics(stop, events):
    # Counts are cumulative. A matched start/end permits differences only
    # for additive counters; never subtract high-water marks.
    out = {}
    latest = {}
    start = None
    for row in events:
        kind = row.get("kind")
        if kind == "touch_diag_start":
            start = row
        elif kind == "hid_control" and row.get("control_stage") in (1,4):
            start = None
        elif kind == "touch_diag":
            d = row.get("touch_diag")
            if (isinstance(d,dict) and counter(d,"v")==1 and counter(d,"manual") in (0,1)):
                latest[d["manual"]] = (row, start if d["manual"] and counter(row,"touch_diag_pair")==1 else None)
            start = None

    manual, begin = latest.get(1, ({}, None))
    def delta(key):
        end = counter(manual,key)
        first = counter(begin,key) if begin is not None else None
        return end-first if first is not None and end is not None and first<=end else None

    for suffix, label in (("queued","入队"),("sent","USB 成功")):
        keys = [f"touch_{phase}_{suffix}" for phase in PHASES]
        out[f"电脑整轮 {label} 按/移/抬"] = joined(counter(stop,k) for k in keys)
        out[f"电脑末次手动区间 {label} 按/移/抬"] = joined(delta(k) for k in keys)
    out["电脑整轮 移动合并"] = counter(stop,"touch_move_merged")
    out["电脑末次手动区间 移动合并"] = delta("touch_move_merged")
    for label,read in (("整轮",lambda k:counter(stop,k)),("末次手动区间",delta)):
        queued, merged = read("touch_move_queued"), read("touch_move_merged")
        out[f"电脑{label} 合并后移动"] = (queued-merged if queued is not None
                                          and merged is not None and queued>=merged else None)
    for suffix,label in (("wait","排队"),("send","USB 调用")):
        peaks = []
        for phase in PHASES:
            key = f"touch_{phase}_"
            peak = counter(stop,key+suffix+"_max_us")
            peaks.append(peak/1000 if counter(stop,key+"sent") and peak is not None else None)
        out[f"电脑整轮 {label}峰值 ms 按/移/抬"] = joined(peaks)
    for mode,title in ((1,"手机末次手动"),(0,"手机末次自动")):
        row,_ = latest.get(mode,({},None))
        d = row.get("touch_diag",{})
        for name,keys in PHONE_FIELDS:
            values = [counter(d,k) for k in keys.split()]
            if keys == "span_x span_y":
                values = [v or None for v in values]
            if keys == "lag_ms" and not any(counter(d,k) for k in ("down","move","up","cancel","button","hover")):
                values = [None]
            out[f"{title} {name}"] = joined(v if v is not None and v<=65535 else None for v in values)
        error = counter(d,"max_bp")
        out[f"{title} 最大偏差"] = f"{error/100:.2f}%" if mode==0 and error is not None and error<=10000 else None
    return out


def comparison(lines):
    """Use only terminal counters and bounded events within the last two runs."""
    runs, pending = [], []
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError):
            return "监控记录不完整，无法比较。"
        if not isinstance(row, dict):
            return "监控格式异常，无法比较。"
        pending.append(row)
        if row.get("kind") == "stopped":
            runs = (runs + [pending])[-2:]
            pending = []
    if not runs:
        return "无已停止会话。"

    details = []
    def metrics(run):
        stop = run[-1]
        def number(key):
            n = stop.get(key)
            return n if type(n) is int and n>=0 else None
        end, duration = number("t_ms"), number("run_ms")
        events = [r for r in run if end is not None and duration is not None
                  and type(r.get("t_ms")) is int and end-duration <= r["t_ms"] <= end]
        detail = {}
        for stage, label in (("decode","包解码"),("convert","转色复制"),
                             ("ui_wait","等待界面"),("present","缩放呈现")):
            prefix = "stage_"+stage+"_"
            count, total, peak = (number(prefix+k) for k in ("n","sum_us","max_us"))
            detail[label+" 次数"] = count
            detail[label+" 均值 ms"] = f"{total/count/1000:.3f}" if count and total is not None else None
            detail[label+" 峰值 ms"] = f"{peak/1000:.3f}" if count and peak is not None else None
            detail[label+" 峰值采样结束 ms"] = next((
                e["run_ms"] for e in events if count and peak is not None
                and e.get("kind") in ("sample","stopped")
                and type(e.get("run_ms")) is int and 0 <= e["run_ms"] <= duration
                and type(e.get(prefix+"win_n")) is int and e[prefix+"win_n"] > 0
                and type(e.get(prefix+"win_max_us")) is int and e[prefix+"win_max_us"] == peak
            ), None)
        detail.update(diagnostics(stop,events))
        details.append(detail)
        modes, deviations = set(), []
        for event in events:
            if event.get("kind") not in ("hid_test","hid_progress","hid_control","touch_diag","touch_diag_start"):
                continue
            if event.get("touch_v")==1:
                profile=event.get("touch_profile")
                modes.add({1:"绝对触控·旧单点",2:"绝对触控·MT"}.get(profile if type(profile) is int else 0,"绝对触控"))
                errors = event.get("hid_error_bp")
                if isinstance(errors,list) and len(errors)==5 and all(type(e) is int and -1<=e<=10000 for e in errors):
                    deviations.extend(e for e in errors if e>=0)
            elif event.get("kind")!="hid_control" or event.get("control_stage")==4:
                modes.add("相对鼠标")
        count = number("control_wait_count")
        peak = number("control_wait_max_us")
        wait = peak/1000 if peak is not None else number("control_wait_max_ms")
        touch_n = number("touch_wait_count")
        touch_sum = number("touch_wait_total_us")
        touch_max = number("touch_wait_max_us")
        return (number("quality_build"),duration,"/".join(sorted(modes)) or None,
                number("touch_sent"),number("touch_failed"),
                round(touch_sum/touch_n/1000,3) if touch_n and touch_sum is not None else None,
                touch_max/1000 if touch_n and touch_max is not None else None,
                f"{max(deviations)/100:.2f}%" if deviations else None,
                count,wait if count else None,number("run_gap_p95_ms"),number("run_gap_p99_ms"),
                number("backpressure_events"),
                number("wheel_started"), number("wheel_completed"),
                number("wheel_cancelled"), number("wheel_edge_skip"),
                number("wheel_cancel_reverse"), number("wheel_cancel_pointer"),
                number("wheel_cancel_input"), number("wheel_cancel_release"),
                number("wheel_steps_requested"), number("wheel_steps_limited"),
                number("wheel_steps_discarded"), number("wheel_steps_merged"),
                number("wheel_distance_milli"), number("wheel_effective_milli"))

    rows = [metrics(r) for r in runs]
    names = ("桌面版本","时长 ms","控制模式记录","手动触控报告","触控失败","触控平均等待 ms","触控最长等待 ms","五点最大已测偏差",
             "控制出队条数","控制最长等待 ms","呈现间隔 P95 ms","呈现间隔 P99 ms","背压次数",
             "桌面滚轮开始","桌面滚轮完成","桌面滚轮取消","桌面滚轮边缘跳过",
             "滚轮中断·反向","滚轮中断·指针移动","滚轮中断·其他输入","滚轮中断·释放",
             "滚轮接收整步","滚轮限流丢弃步数","滚轮其余丢弃步数","滚轮追加合并步数",
             "滚轮滑动距离（千分屏高）","滚轮折合步数（千分步）")
    output = ["指标 | 前次 | 最近" if len(rows)==2 else "指标 | 最近（无前次记录）"]
    for name, values in zip(names,zip(*rows)):
        output.append(" | ".join([name]+[str(v) if v is not None else "未测" for v in values]))
    output.append("电脑统计普通触控，排除自动点击。手动区间取配对快照差值，手机各取末次专页回执。")
    for name in details[0]:
        output.append(" | ".join([name]+["未测" if d[name] is None else str(d[name]) for d in details]))
    return "\n".join(output)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / ".runtime" / "monitor" / "aoa.jsonl"
    try:
        lines = []
        for source in (path.with_suffix(".jsonl.2"), path.with_suffix(".jsonl.1"), path):
            if source == path or source.exists():
                lines.extend(source.read_bytes().splitlines())
        print(comparison(lines))
        print(summary(lines))
    except OSError:
        print("无法读取本地监控，无法判定。")
