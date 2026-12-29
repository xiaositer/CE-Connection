"""Summarize local HID evidence without printing input, identifiers or raw records."""
import json
from pathlib import Path

STEPS = ("左 Shift", "移动", "单击", "拖动", "滚轮")
CAUSES = ("完成", "用户取消", "失焦", "撤权", "挑战超时", "无外接键盘",
          "无外接鼠标", "外接触摸源", "未收到预期事件", "坐标异常",
          "意外事件", "信号异常", "心跳中断")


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
        if (type(result) is not int or type(steps) is not int or not 0 <= steps <= 5
                or result not in (1, 2, 3) or (result == 1 and steps != 5)
                or ("hid_cause" in row and (type(cause) is not int
                    or not 0 <= cause < len(CAUSES) or (result == 1) != (cause == 0)))):
            output.append(f"回执 {i} 格式异常，无法判定。")
            continue
        status = {1: "通过", 2: "取消", 3: "失败"}[result]
        reason = f"，{CAUSES[cause]}" if cause else ""
        output.append(f"回执 {i}：{status}，完成 {steps}/5{reason}")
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
