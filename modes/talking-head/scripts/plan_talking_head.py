#!/usr/bin/env python3
"""口播素材 → 跳切计划（切点表）。

静音检测参数沿用 OpenMontage talking-head pipeline 的口径：
阈值 -35dB、最短静音 0.5s、切点留 0.08s 余量（防切掉词尾）。

两种跳切模式：
  remove     —— 硬跳切，适合抖音/视频号/小红书这类快节奏短视频
  speed_up   —— 静音段 6 倍快放，适合 B 站/LinkedIn 这类长内容

用法：
  python3 plan_talking_head.py --src 素材.mp4 --mode remove --out plan.json
  python3 plan_talking_head.py --src 素材.mp4 --mode remove --out plan.json --min-silence 0.5
"""
import argparse
import json
import os
import re
import subprocess
import sys

SILENCE_START = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END = re.compile(r"silence_end:\s*([0-9.]+)")


def probe_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def detect_silence(path, threshold_db, min_duration):
    """返回 [(静音起, 静音止)]。"""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path,
         "-af", f"silencedetect=noise={threshold_db}dB:d={min_duration}", "-f", "null", "-"],
        capture_output=True, text=True)
    text = proc.stderr
    starts = [float(m) for m in SILENCE_START.findall(text)]
    ends = [float(m) for m in SILENCE_END.findall(text)]
    return list(zip(starts, ends))


def build_cuts(duration, silences, padding):
    """把静音区间换成保留段；再把保留段换成切点。"""
    keep = []
    cursor = 0.0
    for s, e in silences:
        if s - cursor > 0.05:
            keep.append((cursor, s))
        cursor = max(cursor, e)
    if duration - cursor > 0.05:
        keep.append((cursor, duration))

    # 切点两侧各留一点余量，避免切掉词首词尾
    cuts = []
    for i, (s, e) in enumerate(keep):
        start = 0.0 if i == 0 else max(0.0, s - padding)
        end = duration if i == len(keep) - 1 else min(duration, e + padding)
        if end - start > 0.2:
            cuts.append({"id": f"keep_{i + 1:03d}",
                         "in_seconds": round(start, 3),
                         "out_seconds": round(end, 3),
                         "duration_seconds": round(end - start, 3)})
    return cuts


def main():
    ap = argparse.ArgumentParser(description="检测口播素材的静音并生成跳切计划")
    ap.add_argument("--src", required=True, help="源视频")
    ap.add_argument("--out", required=True, help="输出 plan.json")
    ap.add_argument("--mode", choices=["remove", "speed_up", "none"], default="remove")
    ap.add_argument("--threshold-db", type=float, default=-35.0)
    ap.add_argument("--min-silence", type=float, default=0.5)
    ap.add_argument("--padding", type=float, default=0.08)
    args = ap.parse_args()

    if not os.path.exists(args.src):
        sys.exit(f"[plan_talking_head] 找不到素材：{args.src}")

    duration = probe_duration(args.src)
    silences = detect_silence(args.src, args.threshold_db, args.min_silence)

    total_silence = sum(e - s for s, e in silences)
    plan = {
        "version": "1.0",
        "source": os.path.abspath(args.src),
        "source_duration_seconds": round(duration, 3),
        "mode": args.mode,
        "silence_threshold_db": args.threshold_db,
        "min_silence_duration": args.min_silence,
        "padding_seconds": args.padding,
        "silences": [{"start": round(s, 3), "end": round(e, 3)} for s, e in silences],
        "total_silence_seconds": round(total_silence, 3),
        "cuts": [],
        "warnings": [],
    }

    if total_silence > 5.0:
        plan["warnings"].append(
            f"静音共 {total_silence:.1f}s（占 {total_silence / duration * 100:.0f}%），"
            "建议跳切后再继续 —— 长静音既浪费渲染时间，成片里也是死气。")

    if args.mode == "remove":
        plan["cuts"] = build_cuts(duration, silences, args.padding)
    elif args.mode == "speed_up":
        # 快放模式：保留整条时间轴，把静音段标成 6 倍速
        cuts = []
        cursor = 0.0
        for i, (s, e) in enumerate(silences):
            if s - cursor > 0.05:
                cuts.append({"id": f"keep_{i + 1:03d}",
                             "in_seconds": round(cursor, 3),
                             "out_seconds": round(s, 3),
                             "duration_seconds": round(s - cursor, 3),
                             "speed": 1.0})
            cuts.append({"id": f"fast_{i + 1:03d}",
                         "in_seconds": round(s, 3),
                         "out_seconds": round(e, 3),
                         "duration_seconds": round((e - s) / 6.0, 3),
                         "speed": 6.0})
            cursor = max(cursor, e)
        if duration - cursor > 0.05:
            cuts.append({"id": f"keep_{len(cuts) + 1:03d}",
                         "in_seconds": round(cursor, 3),
                         "out_seconds": round(duration, 3),
                         "duration_seconds": round(duration - cursor, 3),
                         "speed": 1.0})
        plan["cuts"] = cuts
    else:
        plan["cuts"] = [{"id": "full", "in_seconds": 0.0,
                         "out_seconds": round(duration, 3),
                         "duration_seconds": round(duration, 3), "speed": 1.0}]

    out_seconds = sum(c["duration_seconds"] for c in plan["cuts"])
    plan["output_duration_seconds"] = round(out_seconds, 3)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)

    print(f"[plan_talking_head] 原片 {duration:.1f}s → 输出 {out_seconds:.1f}s "
          f"（去掉 {total_silence:.1f}s 静音，{len(plan['cuts'])} 段）")
    for w in plan["warnings"]:
        print(f"[plan_talking_head] 提醒：{w}")
    print(f"[plan_talking_head] 写出 {args.out}")


if __name__ == "__main__":
    main()
