"""Offline camera-frame latency summaries. No device access."""
import argparse
import csv
from fractions import Fraction
from pathlib import Path
import re
from statistics import median
import sys
import unicodedata


HEADERS = (
    ["场景", "手机变化帧", "PC变化帧", "相机fps"],
    ["scene", "phone_frame", "pc_frame", "camera_fps"],
)


def read_samples(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) not in HEADERS:
        raise ValueError("缺少或不匹配的 CSV 表头")
    groups = {}
    for row in reader:
        error = f"第 {reader.line_num} 行"
        if len(row) != 4:
            raise ValueError(error + "必须恰有四列")
        scene, phone, pc, rate = (cell.strip(" ") for cell in row)
        if not scene or any(unicodedata.category(c).startswith("C") for c in scene):
            raise ValueError(error + "场景为空或含控制字符")
        if not all(re.fullmatch(r"[0-9]{1,18}", cell) for cell in (phone, pc)):
            raise ValueError(error + "帧号必须为 1 至 18 位非负整数")
        gap = int(pc) - int(phone)
        if gap < 0:
            raise ValueError(error + "PC 帧早于手机帧，请复核配对")
        if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,12})?", rate) or Fraction(rate) <= 0:
            raise ValueError(error + "相机 fps 必须为正的十进制数")
        step = 1000 / Fraction(rate)
        groups.setdefault(scene, []).append((gap * step, step))
    if not groups:
        raise ValueError("没有样本")
    return groups


def summary(samples):
    delays = sorted(delay for delay, _ in samples)
    n = len(delays)
    return (n, median(delays), delays[(95 * n + 99) // 100 - 1], delays[-1],
            sorted({step for _, step in samples}),
            sum(d <= 100 for d in delays), sum(d <= 50 for d in delays))


def report(groups, measured=False):
    yield "人工标记实测，未核验原片" if measured else "模拟数据，仅供验证，不计入实测"
    yield "场景\t样本数\t中位ms\tP95ms\t最大ms\t分辨率ms/帧\t≤100ms\t≤50ms"
    for scene, samples in groups.items():
        n, mid, p95, peak, steps, target, ideal = summary(samples)
        resolution = ",".join(f"{float(s):.6f}" for s in steps)
        yield (f"{scene}\t{n}\t{float(mid):.6f}\t{float(p95):.6f}\t"
               f"{float(peak):.6f}\t{resolution}\t{target}/{n}\t{ideal}/{n}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="同拍帧差统计", allow_abbrev=False)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--measured", action="store_true", help="仅用于人工核对过的真实同拍样本")
    args = parser.parse_args(argv)
    try:
        with args.csv_file.open(encoding="utf-8-sig", newline="") as stream:
            groups = read_samples(stream)
    except (OSError, ValueError, csv.Error) as exc:
        print(f"统计失败，未输出部分结果。{exc}", file=sys.stderr)
        return 2
    print("\n".join(report(groups, args.measured)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
