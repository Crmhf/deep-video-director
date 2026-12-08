#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染图文视频：按 layouts.json 把文字层排到背景上，与背景、BGM 合成输出 mp4。

用法：
    python3 render_text_image.py <作品目录>/temp/spec.json [--dry-run] [--keep-layers]

产物目录（走 config/paths.json）：
    <videoRoot>/<YYYYMMDD>/<作品名>/temp/            文字层 PNG 等中间产物
    <videoRoot>/<YYYYMMDD>/<作品名>/<作品名>-成片-vN.mp4   成片

规格字段见 templates/spec.example.json。文字位置一律按「墨迹包围盒」对齐，
因此 layouts.json 里的百分比与参考视频实测值严格一致，不受字体度量影响。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ti_common import (  # noqa: E402
    LayoutError,
    block_by_role,
    canvas_size,
    hex_to_rgb,
    load_font,
    load_layouts,
    wrap_text,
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
    """把视觉上接近的黄色归为同一组，返回组数。"""
    groups: List[Tuple[int, int, int]] = []
    for c in colors:
        for g in groups:
            if max(abs(c[i] - g[i]) for i in range(3)) <= tol:
                break
        else:
            groups.append(c)
    return len(groups)


def validate(spec: dict, layout: dict, cfg: dict) -> List[str]:
    warnings: List[str] = []
    min_pct = cfg.get("min_font_pct", 1.8)

    fonts = set()
    yellows: List[Tuple[int, int, int]] = []
    for block in layout["blocks"]:
        role = block["role"]
        text = (spec.get("text") or {}).get(role)
        if not text:
            continue
        fonts.add(block["font"])
        rgb = hex_to_rgb(block["color"])
        if is_yellow(rgb):
            yellows.append(rgb)
        if block.get("allow_small"):
            continue
        for key in ("size_pct", "sub_size_pct"):
            if key in block and block[key] < min_pct:
                raise SpecError(
                    f"{role}.{key} = {block[key]}% 低于字号下限 {min_pct}%：改稿或换布局，不压缩字号"
                )

    if len(fonts) > 2:
        raise SpecError(f"一支作品最多两种字体，当前用了 {sorted(fonts)}")
    if yellow_groups(yellows) > 1:
        raise SpecError("一支作品只用一种黄色，当前出现多种黄色")

    for role, text in (spec.get("text") or {}).items():
        if not text:
            continue
        block = block_by_role(layout, role)
        if block is None:
            raise SpecError(f"布局 {spec['layout']} 没有 {role} 块，请从 text 里删掉该字段或换布局")
        max_lines = layout.get("max_lines", {}).get(role)
        if max_lines:
            warnings.append(f"{role} 上限 {max_lines} 行，渲染时会按实际行数检查")
    return warnings


# ---------------------------------------------------------------- 文字层

def layout_lines(block: dict, text: str, cw: int, ch: int) -> List[dict]:
    """把块文本拆成带字体的行；sub_size_pct 存在时第 2 行起换小字号。"""
    main_px = max(1, round(block["size_pct"] / 100.0 * ch))
    sub_px = max(1, round(block.get("sub_size_pct", block["size_pct"]) / 100.0 * ch))
    max_w = round(block.get("max_width_pct", 84) / 100.0 * cw)
    lines: List[dict] = []

    if "sub_size_pct" in block:
        for i, seg in enumerate(text.split("\n")):
            px = main_px if i == 0 else sub_px
            font = load_font(block["font"], px)
            for ln in wrap_text(seg, font, max_w):
                lines.append({"text": ln, "font": font, "para": 0, "size_px": px})
    else:
        font = load_font(block["font"], main_px)
        for pi, para in enumerate(text.split("\n\n")):
            wrapped = wrap_text(para, font, max_w) if para.strip() else [""]
            for ln in wrapped:
                lines.append({"text": ln, "font": font, "para": pi, "size_px": main_px})
    return lines


def render_line_sprite(text: str, font, block: dict, ch: int, stroke_rgb) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """渲染单行（含发光/阴影/描边），返回精灵图与文字本体的墨迹包围盒。"""
    stroke_px = max(0, round(block.get("stroke_pct", 0) / 100.0 * ch))
    fill = hex_to_rgb(block["color"]) + (255,)
    shadow = block.get("shadow")
    glow = block.get("glow")
    blur_sh = max(0, round(shadow["blur_pct"] / 100.0 * ch)) if shadow else 0
    blur_gl = max(0, round(glow["radius_pct"] / 100.0 * ch)) if glow else 0
    pad = 4 + max(blur_sh, blur_gl) * 3

    l, t, r, b = font.getbbox(text, stroke_width=stroke_px)
    w, h = (r - l) + 2 * pad, (b - t) + 2 * pad
    origin = (pad - l, pad - t)

    text_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(text_layer).text(
        origin, text, font=font, fill=fill,
        stroke_width=stroke_px, stroke_fill=stroke_rgb + (255,),
    )
    ink = text_layer.getbbox() or (0, 0, w, h)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if glow:
        g = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gc = hex_to_rgb(glow["color"]) + (255,)
        ImageDraw.Draw(g).text(origin, text, font=font, fill=gc,
                               stroke_width=stroke_px, stroke_fill=gc)
        g = g.filter(ImageFilter.GaussianBlur(blur_gl))
        g.putalpha(g.getchannel("A").point(lambda v: int(v * glow["opacity"])))
        out = Image.alpha_composite(out, g)
    if shadow:
        s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        sc = stroke_rgb + (255,)
        ImageDraw.Draw(s).text(origin, text, font=font, fill=sc,
                               stroke_width=stroke_px, stroke_fill=sc)
        s = s.filter(ImageFilter.GaussianBlur(blur_sh))
        s.putalpha(s.getchannel("A").point(lambda v: int(v * shadow["opacity"])))
        dy = round(shadow.get("dy_pct", 0) / 100.0 * ch)
        shifted = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        shifted.paste(s, (0, dy))
        out = Image.alpha_composite(out, shifted)
    out = Image.alpha_composite(out, text_layer)
    return out, ink


def composite(layer: Image.Image, sprite: Image.Image, x: int, y: int) -> None:
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1 = min(sprite.width, layer.width - x)
    sy1 = min(sprite.height, layer.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    layer.alpha_composite(sprite.crop((sx0, sy0, sx1, sy1)), dest=(x + sx0, y + sy0))


def render_brand(layer: Image.Image, block: dict, text: Optional[str],
                 brand_image: Optional[str], cw: int, ch: int) -> None:
    cx = round(block["x_pct"] / 100.0 * cw)
    top = round(block["y_pct"] / 100.0 * ch)
    if brand_image and os.path.exists(brand_image):
        logo = Image.open(brand_image).convert("RGBA")
        target_h = round(block.get("height_pct", block["size_pct"]) / 100.0 * ch)
        ratio = target_h / logo.height
        logo = logo.resize((max(1, round(logo.width * ratio)), target_h), Image.LANCZOS)
        composite(layer, logo, cx - logo.width // 2, top)
        return
    if not text:
        return
    size_px = max(1, round(block["size_pct"] / 100.0 * ch))
    font = load_font(block["font"], size_px)
    box_color = hex_to_rgb(block.get("box", {}).get("color", "#1E5AA8")) + (255,)
    l, t, r, b = font.getbbox(text)
    pad_x, pad_y = round(size_px * 0.45), round(size_px * 0.28)
    bw, bh = (r - l) + 2 * pad_x, (b - t) + 2 * pad_y
    sprite = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(sprite)
    d.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=round(size_px * 0.22), fill=box_color)
    d.text((pad_x - l, pad_y - t), text, font=font,
           fill=hex_to_rgb(block["color"]) + (255,))
    composite(layer, sprite, cx - bw // 2, top)


def render_block(layer: Image.Image, block: dict, text: str, cw: int, ch: int,
                 stroke_rgb, brand_image: Optional[str] = None) -> dict:
    """把一个块画到 layer 上，返回排版信息。"""
    role = block["role"]
    if role == "brand":
        render_brand(layer, block, text, brand_image, cw, ch)
        return {"role": role, "lines": 1, "note": "角标"}

    lines = layout_lines(block, text, cw, ch)
    if not lines:
        return {"role": role, "lines": 0}

    align = block.get("align", "left")
    x_left = round(block.get("x_pct", 0) / 100.0 * cw)
    x_alt = round(block.get("x_pct_alt", block.get("x_pct", 0)) / 100.0 * cw)
    x_center = x_left
    y = round(block["y_pct"] / 100.0 * ch)
    pitch = block.get("line_pitch", 1.3)
    gap = block.get("paragraph_gap")

    for i, ln in enumerate(lines):
        if i:
            prev = lines[i - 1]
            step = gap if (gap and ln["para"] != prev["para"]) else pitch
            y += round(step * prev["size_px"])
        sprite, ink = render_line_sprite(ln["text"], ln["font"], block, ch, stroke_rgb)
        if align == "center":
            x = x_center - (ink[0] + ink[2]) // 2
        elif align == "stagger":
            x = (x_left - ink[0]) if i % 2 == 0 else (x_alt - ink[2])
        else:
            x = x_left - ink[0]
        composite(layer, sprite, x, y - ink[1])

    return {
        "role": role,
        "lines": len(lines),
        "size_px": lines[0]["size_px"],
        "texts": [ln["text"] for ln in lines],
    }


# ---------------------------------------------------------------- 背景与合成

def probe(path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate,codec_type", "-show_entries",
         "format=duration", "-of", "json", path],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SpecError(f"ffprobe 失败：{out.stderr.strip()}")
    data = json.loads(out.stdout)
    stream = (data.get("streams") or [{}])[0]
    return {
        "width": int(stream.get("width", 0)),
        "height": int(stream.get("height", 0)),
        "duration": float(data.get("format", {}).get("duration", 0) or 0),
    }


def build_command(spec: dict, cw: int, ch: int, fps: int, duration: float,
                  layers: List[dict], work_dir: str, out_path: str) -> List[str]:
    bg = spec.get("background") or {}
    bg_path = bg.get("path")
    is_still = bg.get("type") == "image" or bg.get("still_zoom")
    fade = spec.get("fade") or {}
    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]

    frames = max(1, round(duration * fps))
    if is_still:
        cmd += ["-i", bg_path]
    else:
        cmd += ["-stream_loop", "-1", "-t", f"{duration}", "-i", bg_path]

    for layer in layers:
        cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{duration}",
                "-i", layer["png"]]

    bgm = spec.get("bgm") or {}
    bgm_path = bgm.get("path")
    has_audio = bool(bgm_path and os.path.exists(bgm_path))
    if has_audio:
        cmd += ["-stream_loop", "-1", "-t", f"{duration}", "-i", bgm_path]

    fc: List[str] = []
    if is_still:
        # 平滑推镜：3 倍超采样 + lanczos + 增量式 zoom（zoompan 内部状态逐帧累加，
        # 避免绝对式 z 表达式在整数取整时抖动）
        zoom_to = float(bg.get("zoom_to", 1.08))
        prescale = 3
        rate = (zoom_to - 1.0) / frames
        fc.append(
            f"[0:v]scale={cw*prescale}:{ch*prescale}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={cw*prescale}:{ch*prescale},"
            f"zoompan=z='min(zoom+{rate:.8f},{zoom_to:.4f})':d={frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"s={cw}x{ch}:fps={fps},setsar=1[bg]"
        )
    else:
        fc.append(
            f"[0:v]scale={cw}:{ch}:force_original_aspect_ratio=increase,"
            f"crop={cw}:{ch},setsar=1,fps={fps}[bg]"
        )

    prev = "bg"
    for i, layer in enumerate(layers):
        idx = i + 1
        appear = layer.get("appear") or {}
        start, fade_d = float(appear.get("start", 0)), float(appear.get("fade", 0))
        tag = f"b{i}"
        if fade_d > 0:
            fc.append(f"[{idx}:v]format=rgba,fade=t=in:st={start}:d={fade_d}:alpha=1[{tag}]")
        else:
            fc.append(f"[{idx}:v]format=rgba[{tag}]")
        nxt = f"v{i}"
        fc.append(f"[{prev}][{tag}]overlay=0:0:format=auto[{nxt}]")
        prev = nxt

    vin, vout = float(fade.get("video_in", 0)), float(fade.get("video_out", 0))
    tail = []
    if vin > 0:
        tail.append(f"fade=t=in:st=0:d={vin}")
    if vout > 0:
        tail.append(f"fade=t=out:st={max(0.0, duration - vout):.3f}:d={vout}")
    tail.append("format=yuv420p")
    fc.append(f"[{prev}]" + ",".join(tail) + "[vout]")

    if has_audio:
        vol = float(bgm.get("volume", 0.25))
        ain, aout = float(fade.get("audio_in", 0)), float(fade.get("audio_out", 0))
        af = [f"volume={vol}"]
        if ain > 0:
            af.append(f"afade=t=in:st=0:d={ain}")
        if aout > 0:
            af.append(f"afade=t=out:st={max(0.0, duration - aout):.3f}:d={aout}")
        fc.append(f"[{len(layers) + 1}:a]" + ",".join(af) + "[aout]")

    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]"]
    if has_audio:
        cmd += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-t", f"{duration}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "18", "-preset", "medium", "-movflags", "+faststart", out_path]
    return cmd


# ---------------------------------------------------------------- 主流程

def resolve_asset(path: Optional[str], work: str) -> Optional[str]:
    """把素材路径解析成绝对路径。

    绝对路径原样保留；相对路径按「作品 temp 目录 → 作品目录 → 当前工作目录」
    依次查找，找到第一个存在的就返回它的绝对路径；都不存在时返回作品 temp
    目录下的候选路径（用于报错信息指向明确位置）。
    """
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


def main() -> int:
    ap = argparse.ArgumentParser(description="渲染图文视频")
    ap.add_argument("spec", help="规格 JSON 路径")
    ap.add_argument("--dry-run", action="store_true", help="只渲染文字层并校验，不合成视频")
    ap.add_argument("--keep-layers", action="store_true", help="保留文字层 PNG")
    opts = ap.parse_args()

    try:
        with open(opts.spec, "r", encoding="utf-8") as f:
            spec = json.load(f)
        cfg = load_layouts()
        layout_id = spec["layout"]
        if layout_id not in cfg["layouts"]:
            raise SpecError(f"未知布局 {layout_id}，可选 {sorted(cfg['layouts'])}")
        layout = json.loads(json.dumps(cfg["layouts"][layout_id]))
        for role, ov in (spec.get("overrides") or {}).items():
            block = block_by_role(layout, role)
            if block is None:
                raise SpecError(f"overrides 里的 {role} 在 {layout_id} 中不存在")
            block.update(ov)

        canvas = spec.get("canvas") or {}
        if canvas.get("width") and canvas.get("height"):
            cw, ch = int(canvas["width"]), int(canvas["height"])
        elif canvas.get("ratio"):
            cw, ch = canvas_size(canvas["ratio"])
        else:
            cw, ch = canvas_size(layout.get("ratio", cfg["canvas"]["default_ratio"]))
        fps = int(canvas.get("fps", cfg["canvas"]["fps"]))
        duration = float(spec.get("duration", 10))

        warnings = validate(spec, layout, cfg)
        for w in warnings:
            print(f"  ! {w}")

        bg = spec.get("background") or {}
        work = spec.get("work") or "未命名图文"

        # 素材路径统一解析成绝对路径：绝对路径原样保留；相对路径按
        # 「作品 temp 目录 → 作品目录 → 当前工作目录」依次找。
        # 这样 spec 里写相对路径也不会再依赖调用方的 CWD。
        bg_path = resolve_asset(bg.get("path"), work)
        if bg_path:
            bg["path"] = bg_path
        bgm = spec.get("bgm") or {}
        if bgm.get("path"):
            bgm["path"] = resolve_asset(bgm["path"], work)
            spec["bgm"] = bgm
        if spec.get("brand_image"):
            spec["brand_image"] = resolve_asset(spec["brand_image"], work)

        if not bg_path or not os.path.exists(bg_path):
            raise SpecError(f"背景素材不存在：{bg.get('path')}")
        info = probe(bg_path)
        if not (info["width"] == cw and info["height"] == ch):
            print(f"  · 背景 {info['width']}x{info['height']} → 缩放裁切到 {cw}x{ch}")

        work_dir = P.temp_dir(work)
        os.makedirs(work_dir, exist_ok=True)

        # 文字层文件名带上成片名，批量并行渲染时多个进程不会互相覆盖同一张 PNG
        out_name = os.path.splitext(os.path.basename(spec.get("output") or work))[0]
        out_name = re.sub(r"[^\w一-鿿-]+", "_", out_name) or "layer"

        stroke_rgb = hex_to_rgb(cfg["colors"]["stroke_dark"])
        layers: List[dict] = []
        report: List[dict] = []
        for block in layout["blocks"]:
            role = block["role"]
            text = (spec.get("text") or {}).get(role)
            if not text and role != "brand":
                continue
            if role == "brand" and not text and not spec.get("brand_image"):
                continue
            layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            info_block = render_block(layer, block, text, cw, ch, stroke_rgb,
                                      spec.get("brand_image"))
            png = os.path.join(work_dir, f"layer-{out_name}-{role}.png")
            layer.save(png)
            layers.append({"role": role, "png": png, "appear": block.get("appear")})
            report.append(info_block)

            max_lines = layout.get("max_lines", {}).get(role)
            if max_lines and info_block.get("lines", 0) > max_lines:
                raise SpecError(
                    f"{role} 实际 {info_block['lines']} 行，超过 {layout_id} 上限 {max_lines} 行：改稿或换布局"
                )

        print("=" * 56)
        print(f"{layout_id} {layout['name']} · {cw}x{ch} @ {fps}fps · {duration}s")
        print("=" * 56)
        for r in report:
            if r.get("texts"):
                print(f"  [{r['role']}] {r['lines']} 行 / {r['size_px']}px")
                for t in r["texts"]:
                    print(f"      {t}")
            else:
                print(f"  [{r['role']}] {r.get('note', '')}")

        if opts.dry_run:
            print(f"\n文字层已写入 {work_dir}（dry-run，未合成视频）")
            return 0

        # 成片默认落在作品目录；spec 里的相对 output 按作品目录解析
        out_path = spec.get("output") or os.path.join(
            P.work_dir(work), f"{work}-成片-v{P.next_version(work)}.mp4"
        )
        if not os.path.isabs(out_path):
            out_path = os.path.join(P.work_dir(work), out_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        cmd = build_command(spec, cw, ch, fps, duration, layers, work_dir, out_path)
        print("\n合成中…")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stderr, file=sys.stderr)
            raise SpecError("ffmpeg 合成失败")

        if not opts.keep_layers:
            for layer in layers:
                try:
                    os.remove(layer["png"])
                except OSError:
                    pass

        print(f"\n成片：{out_path}")
        print(f"  {os.path.getsize(out_path) / 1024 / 1024:.2f} MB")
        return 0
    except (SpecError, LayoutError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as e:
        print(f"规格 JSON 解析失败：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
