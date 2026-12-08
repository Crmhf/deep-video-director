#!/usr/bin/env python3
"""跳切计划 → 口播成片（ffmpeg 本地合成）。

处理链（顺序不能改，每一步都依赖上一步）：
  跳切拼接 → 画面增强 → 裁切重构图 → 烧字幕 → 混 BGM（ducking）→ 编码

**字幕时间轴要重映射**：跳切会把源时间轴压短，源字幕的绝对时间对不上成片。
本脚本按切点表把 ASS 的时间线性映射到成片时间轴，再烧进去。

用法：
  python3 render_talking_head.py --plan plan.json --subtitles subs.ass \
      --out 成片.mp4 --target 1080x1920 --crop center
  python3 render_talking_head.py --plan plan.json --out 成片.mp4 --bgm bgm.mp3
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

ASS_TIME = re.compile(r"^(Dialogue:.*?,)(\d+):(\d{2}):(\d{2})\.(\d{2}),(\d+):(\d{2}):(\d{2})\.(\d{2})(.*)$")


def atempo_chain(speed):
    """atempo 单次只支持 0.5–2.0，超出要串联。"""
    parts = []
    s = float(speed)
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.6f}")
    return ",".join(parts)


def build_time_map(cuts):
    """源时间 → 成片时间的分段线性映射。

    每段切点：(源起, 源止, 成片起, 成片止)。
    speed_up 模式下源段比成片段长，映射自然是压缩的。
    """
    mapping = []
    out_cursor = 0.0
    for cut in cuts:
        s_in = float(cut["in_seconds"])
        s_out = float(cut["out_seconds"])
        out_len = float(cut.get("duration_seconds", max(0.0, s_out - s_in)))
        mapping.append((s_in, s_out, out_cursor, out_cursor + out_len))
        out_cursor += out_len
    return mapping


def remap_time(t, mapping):
    """把源时间 t 映射到成片时间；落在被剪掉的区间则返回 None。"""
    for s_in, s_out, o_in, o_out in mapping:
        if s_in <= t <= s_out:
            ratio = (t - s_in) / (s_out - s_in) if s_out > s_in else 0.0
            return o_in + ratio * (o_out - o_in)
    return None


def remap_ass(src, dst, mapping):
    """重映射 ASS 字幕时间轴。跨越切点的 cue 会被裁到最近的保留段。"""
    out_lines = []
    for line in open(src, encoding="utf-8"):
        m = ASS_TIME.match(line.rstrip("\n"))
        if not m:
            out_lines.append(line.rstrip("\n"))
            continue
        head, h1, m1, s1, c1, h2, m2, s2, c2, tail = m.groups()

        def to_sec(hh, mm, ss, cc):
            return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(cc) / 100.0

        def to_ass(sec):
            sec = max(0.0, sec)
            hh = int(sec // 3600)
            mm = int((sec % 3600) // 60)
            ss = int(sec % 60)
            cc = int(round((sec - int(sec)) * 100))
            return f"{hh}:{mm:02d}:{ss:02d}.{cc:02d}"

        t1 = remap_time(to_sec(h1, m1, s1, c1), mapping)
        t2 = remap_time(to_sec(h2, m2, s2, c2), mapping)
        if t1 is None and t2 is None:
            continue
        if t1 is None:
            t1 = t2
        if t2 is None:
            t2 = t1
        if t2 < t1:
            t1, t2 = t2, t1
        out_lines.append(f"{head}{to_ass(t1)},{to_ass(t2)}{tail}")

    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")
    return len([l for l in out_lines if l.startswith("Dialogue:")])


def main():
    ap = argparse.ArgumentParser(description="按跳切计划合成口播成片")
    ap.add_argument("--plan", required=True, help="plan.json（plan_talking_head.py 产出）")
    ap.add_argument("--out", required=True, help="输出 MP4")
    ap.add_argument("--subtitles", default=None, help="源时间轴的 ASS 字幕（会被重映射）")
    ap.add_argument("--bgm", default=None, help="背景音乐文件")
    ap.add_argument("--target", default=None, help="目标分辨率，如 1080x1920")
    ap.add_argument("--crop", choices=["center", "left", "right"], default="center")
    ap.add_argument("--enhance", action="store_true", help="加保守的画面增强（调色 + 锐化）")
    ap.add_argument("--crf", type=int, default=23)
    ap.add_argument("--music-volume", type=float, default=0.18)
    args = ap.parse_args()

    if not os.path.exists(args.plan):
        sys.exit(f"[render_talking_head] 找不到跳切计划：{args.plan}")
    with open(args.plan, encoding="utf-8") as f:
        plan = json.load(f)

    src = plan["source"]
    if not os.path.exists(src):
        sys.exit(f"[render_talking_head] 找不到源素材：{src}")
    cuts = plan.get("cuts") or []
    if not cuts:
        sys.exit("[render_talking_head] 计划里没有切点")

    mapping = build_time_map(cuts)
    filters = []
    vparts, aparts = [], []
    for i, cut in enumerate(cuts):
        s = cut["in_seconds"]
        e = cut["out_seconds"]
        speed = float(cut.get("speed", 1.0))
        filters.append(f"[0:v]trim=start={s}:end={e},setpts=PTS-STARTPTS"
                       + (f",setpts=PTS/{speed}" if speed != 1.0 else "")
                       + f"[v{i}]")
        filters.append(f"[0:a]atrim=start={s}:end={e},asetpts=PTS-STARTPTS"
                       + (f",{atempo_chain(speed)}" if speed != 1.0 else "")
                       + f"[a{i}]")
        vparts.append(f"[v{i}]")
        aparts.append(f"[a{i}]")
    filters.append("".join(vparts) + f"concat=n={len(cuts)}:v=1:a=0[vc]")
    filters.append("".join(aparts) + f"concat=n={len(cuts)}:v=0:a=1[ac]")

    # 画面：裁切 → 缩放 →（可选）增强
    vchain = "[vc]"
    if args.target:
        tw, th = (int(v) for v in args.target.lower().split("x"))
        ratio = tw / th
        # 先按目标比例裁（宽取 min(iw, ih*ratio)，高取 min(ih, iw/ratio)），
        # 再按讲者位置取横向偏移，最后缩放到目标分辨率
        x_expr = {"center": "(iw-ow)/2", "left": "0", "right": "iw-ow"}[args.crop]
        filters.append(f"[vc]crop=w=min(iw\\,ih*{ratio:.6f}):h=min(ih\\,iw/{ratio:.6f})"
                       f":x={x_expr}[c1]")
        filters.append(f"[c1]scale={tw}:{th}[vsc]")
        vchain = "[vsc]"
    if args.enhance:
        filters.append(f"{vchain}eq=brightness=0.02:saturation=1.05:contrast=1.03,"
                       f"unsharp=5:5:0.6:5:5:0.0[venh]")
        vchain = "[venh]"

    # 字幕：重映射后再烧
    ass_path = None
    if args.subtitles:
        if not os.path.exists(args.subtitles):
            sys.exit(f"[render_talking_head] 找不到字幕：{args.subtitles}")
        ass_path = os.path.abspath(args.subtitles + ".remap.ass")
        n = remap_ass(args.subtitles, ass_path, mapping)
        safe = ass_path.replace("\\", "/").replace(":", "\\:")
        filters.append(f"{vchain}subtitles='{safe}'[vsub]")
        vchain = "[vsub]"
        print(f"[render_talking_head] 字幕重映射 {n} 条")

    # 音频：BGM ducking
    inputs = ["-i", src]
    if args.bgm:
        inputs += ["-i", args.bgm]
    filters.append(f"{vchain}null[vout]")

    if args.bgm:
        filters.append(f"[1:a]volume={args.music_volume}[bgm]")
        filters.append("[ac][bgm]sidechaincompress=threshold=0.02:ratio=9:attack=200:"
                       "release=500[ducked]")
        filters.append("[ac][ducked]amix=inputs=2:duration=first:normalize=0[aout]")
    else:
        filters.append("[ac]anull[aout]")

    cmd = (["ffmpeg", "-y", "-v", "error", "-i", src]
           + (["-i", args.bgm] if args.bgm else [])
           + ["-filter_complex", ";".join(filters),
              "-map", "[vout]", "-map", "[aout]",
              "-c:v", "libx264", "-crf", str(args.crf), "-preset", "medium",
              "-pix_fmt", "yuv420p", "-r", "30",
              "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
              "-movflags", "+faststart", args.out])

    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"[render_talking_head] ffmpeg 失败：\n{r.stderr[-2000:]}")
    if ass_path and os.path.exists(ass_path):
        shutil.copyfile(ass_path, ass_path.replace(".remap.ass", ""))

    size = os.path.getsize(args.out)
    print(f"[render_talking_head] 写出 {args.out}（{size / 1024 / 1024:.1f} MB，"
          f"目标时长 {plan.get('output_duration_seconds', 0):.1f}s）")


if __name__ == "__main__":
    main()
