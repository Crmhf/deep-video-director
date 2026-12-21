#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染装框视频：把横屏/1:1 主体视频放进 9:16 竖屏容器，上区放标题，下区可选放品牌/来源文字。

用法：
    python3 render_framed_video.py <作品目录>/temp/spec.json [--dry-run] [--preview 3.0]

产物目录（走 config/paths.json）：
    <videoRoot>/<YYYYMMDD>/<作品名>/temp/                     文字层与底图 PNG
    <videoRoot>/<YYYYMMDD>/<作品名>/<作品名>-成片-vN.mp4        成片

规格字段见 templates/spec.example.json。文字位置按「墨迹包围盒」对齐，
上下区高度由「画布宽 ÷ 主体比例」与布局的 top_ratio 推导，与分辨率无关。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _fv_common import (  # noqa: E402
    LayoutError,
    block_lines,
    brand_sprite,
    composite,
    compute_geometry,
    fit_subject_frame,
    get_layout,
    hex_to_rgb,
    load_config,
    render_band_background,
    resolve_aspect,
    canvas_size,
)

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL_DIR = os.path.dirname(os.path.dirname(MODE_DIR))

sys.path.insert(0, os.path.join(SKILL_DIR, "config"))
import paths as P  # noqa: E402  (config/paths.py)


class SpecError(Exception):
    """规格不满足硬性规则。"""


# ---------------------------------------------------------------- 校验

def is_yellow(rgb: Tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return r > 190 and g > 160 and (r - b) > 40


def yellow_groups(colors: List[Tuple[int, int, int]], tol: int = 16) -> int:
    groups: List[Tuple[int, int, int]] = []
    for c in colors:
        for g in groups:
            if max(abs(c[i] - g[i]) for i in range(3)) <= tol:
                break
        else:
            groups.append(c)
    return len(groups)


def active_blocks(layout: dict, spec: dict) -> List[dict]:
    """返回本次真正参与渲染的块（spec.text 里有内容，或 brand 提供了图片）。"""
    text = spec.get("text") or {}
    out = []
    for block in layout["blocks"]:
        role = block["role"]
        if block.get("kind") == "brand":
            if text.get(role) or spec.get("brand_image"):
                out.append(block)
            continue
        if text.get(role):
            out.append(block)
    return out


def validate(spec: dict, layout: dict, cfg: dict, blocks: List[dict]) -> List[str]:
    warnings: List[str] = []
    min_pct = cfg.get("min_font_pct", 1.8)
    fonts = set()
    yellows: List[Tuple[int, int, int]] = []

    for block in blocks:
        role = block["role"]
        fonts.add(block["font"])
        rgb = hex_to_rgb(block["color"])
        if is_yellow(rgb):
            yellows.append(rgb)
        if block.get("allow_small"):
            continue
        if block["size_pct"] < min_pct:
            raise SpecError(
                f"{role}.size_pct = {block['size_pct']}% 低于字号下限 {min_pct}%：改稿或换布局，不压缩字号"
            )

    if len(fonts) > 2:
        raise SpecError(f"一支作品最多两种字体，当前用了 {sorted(fonts)}")
    if yellow_groups(yellows) > 1:
        raise SpecError("一支作品只用一种黄色，当前出现多种黄色")

    text = spec.get("text") or {}
    for role, value in text.items():
        if not value:
            continue
        if not any(b["role"] == role for b in layout["blocks"]):
            raise SpecError(f"布局 {spec['layout']} 没有 {role} 块，请从 text 里删掉该字段或换布局")
    if text.get("title") is None and text.get("subtitle") is None:
        warnings.append("上区没有任何标题文字：主体区上方会是纯底色")
    if not any(b["band"] == "bottom" for b in blocks):
        warnings.append("下区没有文字：下区为纯底色或主体模糊延伸（这是允许的）")
    return warnings


# ---------------------------------------------------------------- 上下区排版

def band_rect(geo: dict, band: str) -> Tuple[int, int, int, int]:
    if band == "top":
        return (0, 0, geo["canvas"][0], geo["top_h"])
    y0 = geo["subject_y"] + geo["subject_h"]
    return (0, y0, geo["canvas"][0], geo["canvas"][1])


def place_x(align: str, anchor_px: int, ink: Tuple[int, int, int, int]) -> int:
    """返回精灵图左上角 x，使墨迹按 align 对齐到 anchor_px。"""
    if align == "center":
        return anchor_px - (ink[0] + ink[2]) // 2
    if align == "right":
        return anchor_px - ink[2]
    return anchor_px - ink[0]


def render_band(layer: Image.Image, blocks: List[dict], spec: dict, geo: dict,
                band: str, stack_cfg: dict) -> List[dict]:
    """把一个区的所有块排到 layer 上，返回排版信息。"""
    cw, ch = geo["canvas"]
    bx0, by0, bx1, by1 = band_rect(geo, band)
    band_h = by1 - by0
    text = spec.get("text") or {}
    report: List[dict] = []

    stack_items: List[dict] = []
    solo_items: List[dict] = []

    for block in blocks:
        if block["band"] != band:
            continue
        role = block["role"]
        if block.get("kind") == "brand":
            entry = brand_sprite(block, text.get(role), spec.get("brand_image"), cw, ch)
            if entry is None:
                continue
            lines = [entry]
        else:
            lines = block_lines(block, text[role], cw, ch)
            if not lines:
                continue
        line_gap = round(block.get("line_gap_pct", 0.8) / 100.0 * ch)
        heights = [ln["ink"][3] - ln["ink"][1] for ln in lines]
        item_h = sum(heights) + line_gap * (len(lines) - 1)
        item = {"block": block, "lines": lines, "height": item_h, "line_gap": line_gap}
        if block.get("align_v"):
            solo_items.append(item)
        else:
            stack_items.append(item)

    def draw_item(item: dict, y: int) -> None:
        block = item["block"]
        anchor = round(block.get("x_pct", 50) / 100.0 * cw)
        align = block.get("align", "center")
        for ln in item["lines"]:
            ink = ln["ink"]
            x = place_x(align, anchor, ink)
            composite(layer, ln["sprite"], x, y - ink[1])
            y += (ink[3] - ink[1]) + item["line_gap"]

    def stack_height(items: List[dict]) -> int:
        h = 0
        for i, it in enumerate(items):
            if i:
                h += round(items[i]["block"].get("gap_before_pct", 0) / 100.0 * ch)
            h += it["height"]
        return h

    if stack_items:
        total = stack_height(stack_items)
        align_v = stack_cfg.get("align_v", "center")
        pad = round(stack_cfg.get("pad_pct", 0) / 100.0 * ch)
        if align_v == "top":
            y = by0 + pad
        elif align_v == "bottom":
            y = by1 - pad - total
        else:
            y = by0 + (band_h - total) // 2
        if y < by0 or y + total > by1:
            raise SpecError(
                f"{band} 区文字总高 {total}px（{total / ch * 100:.2f}% H）超出该区高度 {band_h}px："
                f"改稿、删行或换主体比例，不压缩字号"
            )
        for i, item in enumerate(stack_items):
            if i:
                y += round(item["block"].get("gap_before_pct", 0) / 100.0 * ch)
            draw_item(item, y)
            y += item["height"]
            report.append({"role": item["block"]["role"], "band": band,
                           "lines": len(item["lines"]),
                           "texts": [ln["text"] for ln in item["lines"]]})

    for item in solo_items:
        block = item["block"]
        align_v = block.get("align_v", "bottom")
        pad = round(block.get("pad_pct", 0) / 100.0 * ch)
        if align_v == "top":
            y = by0 + pad
        elif align_v == "bottom":
            y = by1 - pad - item["height"]
        else:
            y = by0 + (band_h - item["height"]) // 2
        if y < by0 or y + item["height"] > by1:
            raise SpecError(
                f"{block['role']} 超出 {band} 区高度 {band_h}px：改稿或换主体比例"
            )
        draw_item(item, y)
        report.append({"role": block["role"], "band": band, "lines": len(item["lines"]),
                       "texts": [ln["text"] for ln in item["lines"]]})
    return report


# ---------------------------------------------------------------- 素材探测

def probe(path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=index,codec_type,width,height,r_frame_rate", "-show_entries",
         "format=duration", "-of", "json", path],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SpecError(f"ffprobe 失败：{out.stderr.strip()}")
    data = json.loads(out.stdout)
    info = {"width": 0, "height": 0, "fps": 0.0, "duration": 0.0, "has_audio": False}
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video" and not info["width"]:
            info["width"] = int(s.get("width", 0))
            info["height"] = int(s.get("height", 0))
            num, _, den = (s.get("r_frame_rate") or "0/1").partition("/")
            try:
                info["fps"] = float(num) / float(den or 1)
            except (ValueError, ZeroDivisionError):
                info["fps"] = 0.0
        if s.get("codec_type") == "audio":
            info["has_audio"] = True
    info["duration"] = float(data.get("format", {}).get("duration", 0) or 0)
    return info


def resolve_asset(path: Optional[str], work: str) -> Optional[str]:
    """绝对路径原样保留；相对路径按「作品 temp 目录 → 作品目录 → 当前工作目录」查找。"""
    if not path:
        return None
    if os.path.isabs(path):
        return path
    candidates = [
        os.path.join(P.temp_dir(work), path),
        os.path.join(P.work_dir(work), path),
        os.path.abspath(path),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return candidates[0]


def grab_frame(path: str, t: float, w: int, h: int) -> Image.Image:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", path, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout
    return Image.frombytes("RGB", (w, h), raw)


def escape_filter_path(path: str) -> str:
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


# ---------------------------------------------------------------- ffmpeg 命令

def build_bgm_duck_expr(duck: List[dict], base: float) -> str:
    r"""BGM 在若干区间里压低的 volume 表达式。

    duck = [{"from": 12.0, "to": 24.0, "volume": 0.014}, ...]
    表达式形如 volume='if(between(t\,12\,24)\,0.014\,0.045)':eval=frame
    （逗号要转义，否则会被当成 filter 之间的分隔符）。
    """
    expr = f"{base:.6f}"
    for d in sorted(duck, key=lambda x: float(x.get("from", 0))):
        a = float(d.get("from", 0))
        b = float(d.get("to", 0))
        v = float(d.get("volume", base))
        expr = f"if(between(t\\,{a:.3f}\\,{b:.3f})\\,{v:.6f}\\,{expr})"
    return f"'{expr}'"


def build_command(spec: dict, geo: dict, cw: int, ch: int, fps: int, duration: float,
                  subject_path: str, has_subject_audio: bool,
                  band_png: Optional[str], text_png: str, out_path: str) -> List[str]:
    subj = spec.get("subject") or {}
    band = spec.get("band") or {}
    fade = spec.get("fade") or {}
    start = float(subj.get("start", 0))
    fit = subj.get("fit", "cover")
    hs, sy = geo["subject_h"], geo["subject_y"]

    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        cmd += ["-ss", f"{start}"]
    cmd += ["-t", f"{duration}", "-i", subject_path]
    idx = 1
    if band_png:
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration}", "-i", band_png]
        band_idx = idx
        idx += 1
    else:
        band_idx = None
    cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration}", "-i", text_png]
    text_idx = idx
    idx += 1

    bgm = spec.get("bgm") or {}
    bgm_path = bgm.get("path")
    has_bgm = bool(bgm_path and os.path.exists(bgm_path))
    if has_bgm:
        cmd += ["-stream_loop", "-1", "-t", f"{duration}", "-i", bgm_path]
        bgm_idx = idx
        idx += 1

    fc: List[str] = []
    if fit == "contain":
        pad_color = (spec.get("band") or {}).get("subject_pad_color", "#000000")
        subj_chain = (f"fps={fps},scale={cw}:{hs}:force_original_aspect_ratio=decrease,"
                      f"pad={cw}:{hs}:(ow-iw)/2:(oh-ih)/2:color={pad_color},setsar=1")
    else:
        subj_chain = (f"fps={fps},scale={cw}:{hs}:force_original_aspect_ratio=increase,"
                      f"crop={cw}:{hs},setsar=1")
    # 主体水印/台标擦除:subject.delogo = "x=..:y=..:w=..:h=.." 或这种字符串的数组。
    # 必须插在 scale 之前,按**源片原始坐标**给(不是显示坐标)。
    delogo = subj.get("delogo")
    if delogo:
        boxes = delogo if isinstance(delogo, list) else [delogo]
        dl = ",".join(f"delogo={b}" for b in boxes if b)
        if dl:
            subj_chain = subj_chain.replace(f"fps={fps},", f"fps={fps},{dl},", 1)
    subs = spec.get("subtitles") or {}
    if subs.get("path") and os.path.exists(subs["path"]):
        style = subs.get("force_style")
        chain = f"subtitles='{escape_filter_path(subs['path'])}'"
        if style:
            chain += f":force_style='{style}'"
        subj_chain += f",{chain}"

    if band_png:
        fc.append(f"[{band_idx}:v]fps={fps}[bg]")
        fc.append(f"[0:v]{subj_chain}[subj]")
        base = "bg"
    else:
        sigma = max(1.0, float(band.get("blur_sigma_pct", 3.0)) / 100.0 * ch)
        bright = float(band.get("brightness", 1.0))
        sat = float(band.get("saturation", 1.0))
        fc.append(f"[0:v]fps={fps},split=2[s0][s1]")
        fc.append(f"[s0]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},"
                  f"gblur=sigma={sigma:.2f},eq=brightness={bright - 1.0:.3f}:saturation={sat:.3f}[bg]")
        fc.append(f"[s1]{subj_chain}[subj]")
        base = "bg"

    fc.append(f"[{base}][subj]overlay=0:{sy}:format=auto[comp]")

    tf = spec.get("text_fade") or {}
    t_start, t_dur = float(tf.get("start", 0)), float(tf.get("duration", 0))
    if t_dur > 0:
        fc.append(f"[{text_idx}:v]format=rgba,fade=t=in:st={t_start}:d={t_dur}:alpha=1[txt]")
    else:
        fc.append(f"[{text_idx}:v]format=rgba[txt]")
    fc.append("[comp][txt]overlay=0:0:format=auto[vtext]")

    vin, vout = float(fade.get("video_in", 0)), float(fade.get("video_out", 0))
    tail = []
    if vin > 0:
        tail.append(f"fade=t=in:st=0:d={vin}")
    if vout > 0:
        tail.append(f"fade=t=out:st={max(0.0, duration - vout):.3f}:d={vout}")
    tail.append("format=yuv420p")
    fc.append("[vtext]" + ",".join(tail) + "[vout]")

    keep_audio = bool(subj.get("keep_audio", True)) and has_subject_audio
    audio_labels: List[str] = []
    if keep_audio:
        vol = float(subj.get("audio_volume", 1.0))
        fc.append(f"[0:a]aresample=44100,volume={vol}[asub]")
        audio_labels.append("asub")
    if has_bgm:
        vol = float(bgm.get("volume", 0.2))
        af = [f"aresample=44100"]
        # bgm.duck：可选的「某几段把 BGM 压低」区间（方案二 H2 的解说段落用）。
        # 不给 duck 时行为与从前完全一样。
        duck = bgm.get("duck")
        if duck:
            af.append(f"volume={build_bgm_duck_expr(duck, vol)}:eval=frame")
        else:
            af.append(f"volume={vol}")
        ain, aout = float(fade.get("audio_in", 0)), float(fade.get("audio_out", 0))
        if ain > 0:
            af.append(f"afade=t=in:st=0:d={ain}")
        if aout > 0:
            af.append(f"afade=t=out:st={max(0.0, duration - aout):.3f}:d={aout}")
        fc.append(f"[{bgm_idx}:a]" + ",".join(af) + "[abgm]")
        audio_labels.append("abgm")

    if len(audio_labels) == 2:
        # duration=longest：实测 duration=first 在同一 filter_complex 里还有视频分支时，
        # 会把音轨截短约 0.5 秒（视频 19.2s / 音频 18.66s）。两路输入都被 -t 限到同一
        # 时长，longest 与 first 的本意一致，再由输出 -t 收口。
        fc.append(f"[{audio_labels[0]}][{audio_labels[1]}]"
                  f"amix=inputs=2:normalize=0:duration=longest[aout]")
    elif len(audio_labels) == 1:
        fc.append(f"[{audio_labels[0]}]anull[aout]")

    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]"]
    if audio_labels:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    # 编码参数可由方案覆盖(enc["crf"] / enc["preset"])。
    # 批量出片时用 crf 26 + preset veryfast:体积能降到原来的三分之一,
    # 几何与观感不受影响(方案 H1 的批量生产一节也是这么说的)。
    enc = spec.get("enc") or {}
    crf = str(enc.get("crf", 18))
    preset = str(enc.get("preset", "medium"))
    cmd += ["-t", f"{duration}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", crf, "-preset", preset, "-movflags", "+faststart", out_path]
    return cmd


# ---------------------------------------------------------------- 主流程

def main() -> int:
    ap = argparse.ArgumentParser(description="渲染装框视频")
    ap.add_argument("spec", help="规格 JSON 路径")
    ap.add_argument("--dry-run", action="store_true", help="只做校验并输出文字层与底图，不合成视频")
    ap.add_argument("--preview", type=float, metavar="秒",
                    help="只合成指定时间点的一张预览图（PNG），用于版面检查")
    ap.add_argument("--keep-layers", action="store_true", help="保留文字层与底图 PNG")
    opts = ap.parse_args()

    try:
        with open(opts.spec, "r", encoding="utf-8") as f:
            spec = json.load(f)
        cfg = load_config()
        layout_id = spec["layout"]
        layout = get_layout(layout_id)
        for role, ov in (spec.get("overrides") or {}).items():
            block = next((b for b in layout["blocks"] if b["role"] == role), None)
            if block is None:
                raise SpecError(f"overrides 里的 {role} 在 {layout_id} 中不存在")
            block.update(ov)
        for key in ("top_ratio", "band", "band_stack", "default_subject_aspect"):
            if key in (spec.get("layout_overrides") or {}):
                layout[key] = spec["layout_overrides"][key]

        canvas = spec.get("canvas") or {}
        if canvas.get("width") and canvas.get("height"):
            cw, ch = int(canvas["width"]), int(canvas["height"])
        else:
            cw, ch = canvas_size(canvas.get("ratio", cfg["canvas"]["default_ratio"]))

        work = spec.get("work") or "未命名装框视频"
        subj = spec.get("subject") or {}
        subject_path = resolve_asset(subj.get("path"), work)
        if not subject_path or not os.path.exists(subject_path):
            raise SpecError(f"主体视频不存在：{subj.get('path')}")
        info = probe(subject_path)

        aspect_name = subj.get("aspect") or layout.get("default_subject_aspect", "auto")
        aspect = resolve_aspect(aspect_name, info["width"], info["height"])
        geo = compute_geometry(cw, ch, aspect, float(layout.get("top_ratio", 0.5)))

        fps = int(canvas.get("fps") or round(info["fps"] or cfg["canvas"]["fps"]))
        duration = float(spec.get("duration") or info["duration"])
        if duration <= 0:
            raise SpecError("无法确定时长：spec.duration 缺失且主体视频时长为 0")

        blocks = active_blocks(layout, spec)
        for w in validate(spec, layout, cfg, blocks):
            print(f"  ! {w}")

        band = dict(layout.get("band") or {})
        band.update(spec.get("band") or {})
        spec["band"] = band

        # 文字层
        layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        report: List[dict] = []
        for band_name in ("top", "bottom"):
            stack_cfg = (layout.get("band_stack") or {}).get(band_name, {})
            report += render_band(layer, blocks, spec, geo, band_name, stack_cfg)

        for r in report:
            max_lines = (layout.get("max_lines") or {}).get(r["role"])
            if max_lines and r["lines"] > max_lines:
                raise SpecError(
                    f"{r['role']} 实际 {r['lines']} 行，超过 {layout_id} 上限 {max_lines} 行：改稿或换布局"
                )

        work_dir = P.temp_dir(work)
        os.makedirs(work_dir, exist_ok=True)
        text_png = os.path.join(work_dir, "layer-文字层.png")
        layer.save(text_png)

        print("=" * 60)
        print(f"{layout_id} {layout['name']} · {cw}x{ch} @ {fps}fps · {duration:.2f}s")
        print(f"主体 {info['width']}x{info['height']} → 比例 {geo['aspect']} · "
              f"上区 {geo['top_h']}px（{geo['top_pct']}%）· "
              f"主体区 {geo['subject_h']}px（{geo['subject_pct']}%）· "
              f"下区 {geo['bottom_h']}px（{geo['bottom_pct']}%）")
        print("=" * 60)
        for r in report:
            print(f"  [{r['band']}/{r['role']}] {r['lines']} 行")
            for t in r["texts"]:
                print(f"      {t}")

        # 底图：blur 版式没有静态底图
        band_png: Optional[str] = None
        if band.get("style", "solid") != "blur":
            band_png = os.path.join(work_dir, "layer-上下区底图.png")
            render_band_background(band, cw, ch, geo).save(band_png)

        if opts.preview is not None:
            frame = grab_frame(subject_path, float(subj.get("start", 0)) + opts.preview,
                               info["width"], info["height"])
            base = render_band_background(band, cw, ch, geo, subject_frame=frame)
            base.paste(fit_subject_frame(frame, cw, geo["subject_h"], subj.get("fit", "cover"),
                                         band.get("subject_pad_color", "#000000")),
                       (0, geo["subject_y"]))
            base = Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")
            out_png = os.path.join(work_dir, f"预览-{layout_id}-{opts.preview:.1f}s.png")
            base.save(out_png)
            print(f"\n预览图已写入 {out_png}")
            return 0

        if opts.dry_run:
            print(f"\n文字层已写入 {work_dir}（dry-run，未合成视频）")
            return 0

        out_path = spec.get("output") or os.path.join(
            P.work_dir(work), f"{work}-成片-v{P.next_version(work)}.mp4"
        )
        if not os.path.isabs(out_path):
            out_path = os.path.join(P.work_dir(work), out_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)

        cmd = build_command(spec, geo, cw, ch, fps, duration, subject_path,
                            info["has_audio"], band_png, text_png, out_path)
        print("\n合成中…")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stderr.strip(), file=sys.stderr)
            raise SpecError("ffmpeg 合成失败，见上方 stderr")
        if not opts.keep_layers:
            for p in (text_png, band_png):
                if p and os.path.exists(p):
                    os.remove(p)
        print(f"成片：{out_path}")
        print(f"大小：{os.path.getsize(out_path) / 1e6:.2f} MB")
        return 0
    except (SpecError, LayoutError) as e:
        print(f"\n[错误] {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
