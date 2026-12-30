"""Summarize local HID evidence without printing input, identifiers or raw records."""
import json
from pathlib import Path

STEPS = ("左 Shift", "移动", "单击", "拖动", "滚轮")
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
                progress = STEPS[step]
            continue
        if row.get("kind") != "hid_test":
            continue
        i += 1
        progress = None
        result, steps = row.get("hid_result"), row.get("hid_steps")
        cause = row.get("hid_cause")
        items, times = row.get("hid_items"), row.get("hid_ms")
        detailed = "hid_items" in row or "hid_ms" in row
        if (type(result) is not int or type(steps) is not int or not 0 <= steps <= 5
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
            for label, code, ms in zip(STEPS, items, times):
                output.append(f"  {label}：{CAUSES[code]}，{ms} ms")
    if progress:
        output.append(f"末次进度为{progress}，未见后续结果，无法判定。")
    elif not i:
        output.append("没有 HID 回执，无法判定手机是否收到输入。")
    return "\n".join(output)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / ".runtime" / "monitor" / "aoa.jsonl"
    try:
        with path.open("rb") as lines:
            print(summary(lines))
    except OSError:
        print("无法读取本地监控，无法判定。")
