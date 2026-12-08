#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""framed-video Mode 共享工具：布局加载、几何推导、字体解析、中文换行、文字精灵与上下区底图。

被 plan_framed_video.py 与 render_framed_video.py 共用，不单独执行。

说明：字体解析与中文换行与 text-image 的 _ti_common.py 逻辑相同，这里是有意保留的一份
独立实现，避免两个 Mode 互相 import 造成耦合；等第三个 Mode 也要用时再提升为共享模块。
"""
from __future__ import annotations

import json
import math
import os
import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL_ROOT = os.path.dirname(os.path.dirname(MODE_DIR))
LAYOUTS_PATH = os.path.join(MODE_DIR, "layouts", "layouts.json")

# 避头尾：这些标点不能出现在行首 / 行尾
CLOSERS = set("，。、；：！？）」』》”’…—·%")
OPENERS = set("（「『《“‘")

MIN_FONT_PCT = 1.8  # 字号下限（画布高度百分比），低于此值手机不可读


class LayoutError(Exception):
    """布局或规格不满足硬性规则。"""


@lru_cache(maxsize=1)
def load_config() -> dict:
    with open(LAYOUTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_layout(layout_id: str) -> dict:
    cfg = load_config()
    if layout_id not in cfg["layouts"]:
        raise LayoutError(f"未知布局 {layout_id}，可选 {sorted(cfg['layouts'])}")
    return json.loads(json.dumps(cfg["layouts"][layout_id]))


def canvas_size(ratio: str) -> Tuple[int, int]:
    ratios = load_config()["canvas"]["ratios"]
    if ratio not in ratios:
        raise LayoutError(f"未知画布比例 {ratio}，可选：{', '.join(sorted(ratios))}")
    w, h = ratios[ratio]
    return int(w), int(h)


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) != 6:
        raise LayoutError(f"颜色必须是 #RRGGBB：{value}")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


# ---------------------------------------------------------------- 几何

def resolve_aspect(name: str, src_w: int, src_h: int) -> float:
    """把主体比例解析成数值。auto 沿用素材比例并夹在 1.0–1.78。"""
    cfg = load_config()["subject"]["aspects"]
    if name in cfg:
        return float(cfg[name])
    if name == "auto":
        if not src_w or not src_h:
            raise LayoutError("aspect=auto 需要先探测到主体视频尺寸")
        a = src_w / src_h
        return max(1.0, min(1.78, a))
    try:
        return float(name)
    except ValueError:
        raise LayoutError(f"未知主体比例 {name}，可选 {sorted(cfg)} 或 auto")


def compute_geometry(cw: int, ch: int, aspect: float, top_ratio: float) -> dict:
    """主体区永远满宽；剩余高度按 top_ratio 分给上下区。"""
    hs = int(round(cw / aspect))
    hs = max(2, min(ch, hs - hs % 2))
    remain = ch - hs
    top_h = int(round(remain * top_ratio))
    return {
        "canvas": [cw, ch],
        "aspect": round(aspect, 4),
        "subject_h": hs,
        "subject_y": top_h,
        "top_h": top_h,
        "bottom_h": remain - top_h,
        "top_pct": round(top_h / ch * 100, 2),
        "subject_pct": round(hs / ch * 100, 2),
        "bottom_pct": round((remain - top_h) / ch * 100, 2),
    }


# ---------------------------------------------------------------- 字体

def _split_font_ref(ref: str) -> Tuple[str, int]:
    if "#" in ref:
        path, _, idx = ref.rpartition("#")
        if idx.isdigit():
            return path, int(idx)
    return ref, 0


def _classify_user_font(filename: str, aliases: Dict[str, List[str]]) -> Optional[str]:
    low = filename.lower()
    for role, keys in aliases.items():
        if any(k.lower() in low for k in keys):
            return role
    return None


def _font_dirs(cfg: dict) -> List[str]:
    """字体查找顺序：技能根共享目录优先，其次本 Mode 专属目录。

    共享目录（默认 ``<技能根>/font/``）里的字体对所有 Mode 生效，
    同一份字体在哪个 Mode 渲染都一致；本 Mode 目录只放该 Mode 专用的字体。
    """
    dirs: List[str] = []
    shared = cfg.get("shared_dir")
    if shared:
        dirs.append(os.path.join(SKILL_ROOT, shared))
    dirs.append(os.path.join(MODE_DIR, cfg["user_dir"]))
    return dirs


def _user_fonts() -> Dict[str, str]:
    """扫描共享字体目录与本 Mode 的 assets/font，按文件名归入 serif / sans。"""
    cfg = load_config()["fonts"]
    found: Dict[str, str] = {}
    for user_dir in _font_dirs(cfg):
        if not os.path.isdir(user_dir):
            continue
        for name in sorted(os.listdir(user_dir)):
            if not name.lower().endswith((".ttf", ".otf", ".ttc")):
                continue
            role = _classify_user_font(name, cfg["user_alias"])
            if role and role not in found:
                found[role] = os.path.join(user_dir, name)
    return found


@lru_cache(maxsize=64)
def resolve_font_path(role: str) -> str:
    cfg = load_config()["fonts"]
    if role not in ("serif", "sans"):
        raise LayoutError(f"未知字体角色 {role}，只能是 serif / sans")
    user = _user_fonts().get(role)
    if user:
        return user
    for ref in cfg[role]["candidates"]:
        path, _ = _split_font_ref(ref)
        if os.path.exists(path):
            return ref
    raise LayoutError(
        f"找不到可用的 {role} 字体。候选：{cfg[role]['candidates']}；"
        f"或把字体放进共享目录 {_font_dirs(cfg)[0]}/ 或本 Mode 的 "
        f"{cfg['user_dir']}/（文件名含 serif/song/宋 或 sans/hei/黑）。"
    )


@lru_cache(maxsize=256)
def load_font(role: str, size_px: int) -> ImageFont.FreeTypeFont:
    ref = resolve_font_path(role)
    path, index = _split_font_ref(ref)
    return ImageFont.truetype(path, size_px, index=index)


# ---------------------------------------------------------------- 换行

def tokenize(text: str) -> List[str]:
    tokens: List[str] = []
    buf = ""
    for ch in text:
        if ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        elif re.match(r"[A-Za-z0-9@_&.'\-+#]", ch):
            buf += ch
        else:
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
    if buf:
        tokens.append(buf)
    return tokens


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    """按像素宽度换行，尊重显式 \\n，并做中文避头尾。"""
    out: List[str] = []
    for para in text.split("\n"):
        if not para:
            out.append("")
            continue
        cur: List[str] = []
        cur_w = 0.0
        for tok in tokenize(para):
            w = font.getlength(tok)
            if cur and cur_w + w > max_width:
                if tok in CLOSERS:
                    cur.append(tok)
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
                    continue
                if cur and cur[-1] in OPENERS:
                    moved = cur.pop()
                    out.append("".join(cur))
                    cur, cur_w = [moved], font.getlength(moved)
                else:
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
            if w > max_width and not cur:
                acc = ""
                for ch in tok:
                    if font.getlength(acc + ch) > max_width and acc:
                        out.append(acc)
                        acc = ch
                    else:
                        acc += ch
                cur, cur_w = [acc], font.getlength(acc)
                continue
            cur.append(tok)
            cur_w += w
        if cur:
            out.append("".join(cur))
    return out


def count_cjk(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


# ---------------------------------------------------------------- 文字精灵

def render_line_sprite(text: str, font: ImageFont.FreeTypeFont, block: dict, ch: int
                       ) -> Tuple[Image.Image, Tuple[int, int, int, int]]:
    """渲染单行（含描边/阴影），返回精灵图与文字本体的墨迹包围盒。"""
    stroke_px = max(0, round(block.get("stroke_pct", 0) / 100.0 * ch))
    stroke_rgb = hex_to_rgb(block.get("stroke_color", "#1A1A1A"))
    fill = hex_to_rgb(block["color"]) + (255,)
    shadow = block.get("shadow")
    blur_sh = max(0, round(shadow["blur_pct"] / 100.0 * ch)) if shadow else 0
    pad = 4 + blur_sh * 3

    l, t, r, b = font.getbbox(text, stroke_width=stroke_px)
    w, h = (r - l) + 2 * pad, (b - t) + 2 * pad
    origin = (pad - l, pad - t)

    text_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(text_layer).text(origin, text, font=font, fill=fill,
                                    stroke_width=stroke_px, stroke_fill=stroke_rgb + (255,))
    ink = text_layer.getbbox() or (0, 0, w, h)

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if shadow:
        s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(s).text(origin, text, font=font, fill=stroke_rgb + (255,),
                               stroke_width=stroke_px, stroke_fill=stroke_rgb + (255,))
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


def block_lines(block: dict, text: str, cw: int, ch: int) -> List[dict]:
    """把块文本拆成带字体的行；每行返回精灵与墨迹盒。"""
    size_px = max(1, round(block["size_pct"] / 100.0 * ch))
    font = load_font(block["font"], size_px)
    max_w = round(block.get("max_width_pct", 92) / 100.0 * cw)
    lines: List[dict] = []
    for ln in wrap_text(text, font, max_w):
        sprite, ink = render_line_sprite(ln, font, block, ch)
        lines.append({"text": ln, "font": font, "size_px": size_px,
                      "sprite": sprite, "ink": ink})
    return lines


def brand_sprite(block: dict, text: Optional[str], brand_image: Optional[str],
                 cw: int, ch: int) -> Optional[dict]:
    """品牌标识：优先用图片，否则用文字。返回与 block_lines 同构的单个条目。"""
    if brand_image and os.path.exists(brand_image):
        logo = Image.open(brand_image).convert("RGBA")
        target_h = max(1, round(block.get("height_pct", block["size_pct"]) / 100.0 * ch))
        ratio = target_h / logo.height
        logo = logo.resize((max(1, round(logo.width * ratio)), target_h), Image.LANCZOS)
        return {"text": "[brand_image]", "size_px": target_h, "sprite": logo,
                "ink": (0, 0, logo.width, logo.height)}
    if not text:
        return None
    return block_lines(block, text, cw, ch)[0]


def measure_block(block: dict, text: str, cw: int, ch: int) -> dict:
    """不落盘地测量一个块：行数、每行墨迹宽高、块总高。"""
    lines = block_lines(block, text, cw, ch)
    if not lines:
        return {"role": block["role"], "lines": 0, "height": 0, "widths": []}
    line_gap = round(block.get("line_gap_pct", 0) / 100.0 * ch)
    heights = [ln["ink"][3] - ln["ink"][1] for ln in lines]
    widths = [ln["ink"][2] - ln["ink"][0] for ln in lines]
    total = sum(heights) + line_gap * (len(lines) - 1)
    return {"role": block["role"], "lines": len(lines), "height": total,
            "widths": widths, "heights": heights, "texts": [ln["text"] for ln in lines]}


# ---------------------------------------------------------------- 上下区底图

def _vertical_gradient(w: int, h: int, colors: List[str]) -> Image.Image:
    stops = [hex_to_rgb(c) for c in colors]
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        pos = t * (len(stops) - 1)
        i = min(len(stops) - 2, int(pos))
        f = pos - i
        c = tuple(round(stops[i][k] + (stops[i + 1][k] - stops[i][k]) * f) for k in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def _draw_arcs(img: Image.Image, box: Tuple[int, int, int, int], color: str) -> None:
    """深蓝渐变版式的装饰弧线（参考 F3 下区）。弧线只画在该区内，不外溢到上区。"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rgb = hex_to_rgb(color)
    for k, (ry, alpha, width) in enumerate(((1.9, 70, 3), (2.4, 48, 2), (3.0, 32, 2))):
        cy = y0 + h * 0.15
        d.ellipse([x0 - w * 0.35, cy - h * ry, x1 + w * 0.55, cy + h * ry],
                  outline=rgb + (alpha,), width=max(1, round(width * w / 720)))
    merged = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    img.paste(merged.crop((x0, y0, x1, y1)), (x0, y0))


def render_band_background(band: dict, cw: int, ch: int, geo: dict,
                           subject_frame: Optional[Image.Image] = None) -> Image.Image:
    """生成整幅画布的上下区底图（主体区会被主体视频盖住）。

    blur 版式需要一张主体帧来生成模糊延伸底；没有主体帧时返回纯色兜底。
    """
    style = band.get("style", "solid")
    if style == "blur" and subject_frame is not None:
        base = subject_frame.resize((cw, ch), Image.LANCZOS)
        sigma = max(1.0, band.get("blur_sigma_pct", 3.0) / 100.0 * ch)
        base = base.filter(ImageFilter.GaussianBlur(sigma))
        b = float(band.get("brightness", 1.0))
        s = float(band.get("saturation", 1.0))
        if b != 1.0 or s != 1.0:
            from PIL import ImageEnhance
            if s != 1.0:
                base = ImageEnhance.Color(base).enhance(s)
            if b != 1.0:
                base = ImageEnhance.Brightness(base).enhance(b)
        return base.convert("RGB")

    if style == "blur":
        style = "solid"  # 没有主体帧（dry-run）时退回纯色

    top_colors = band.get("top_colors") or [band.get("top_color", "#213466")]
    bottom_colors = band.get("bottom_colors") or [band.get("bottom_color", "#31437B")]
    img = Image.new("RGB", (cw, ch), hex_to_rgb(bottom_colors[-1]))
    if geo["top_h"] > 0:
        img.paste(_vertical_gradient(cw, geo["top_h"], top_colors), (0, 0))
    if geo["bottom_h"] > 0:
        y0 = geo["subject_y"] + geo["subject_h"]
        img.paste(_vertical_gradient(cw, geo["bottom_h"], bottom_colors), (0, y0))
        if band.get("decor") == "arcs":
            _draw_arcs(img, (0, y0, cw, ch), band.get("accent_color", "#09337D"))
    return img


def fit_subject_frame(frame: Image.Image, cw: int, hs: int, fit: str,
                      pad_color: str = "#000000") -> Image.Image:
    """把主体帧放进 cw×hs 的主体区：cover 裁切填满，contain 完整放入并补边。"""
    if fit == "contain":
        scale = min(cw / frame.width, hs / frame.height)
        nw, nh = max(1, round(frame.width * scale)), max(1, round(frame.height * scale))
        canvas = Image.new("RGB", (cw, hs), hex_to_rgb(pad_color))
        canvas.paste(frame.resize((nw, nh), Image.LANCZOS),
                     ((cw - nw) // 2, (hs - nh) // 2))
        return canvas
    scale = max(cw / frame.width, hs / frame.height)
    nw, nh = max(cw, round(frame.width * scale)), max(hs, round(frame.height * scale))
    big = frame.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - cw) // 2, (nh - hs) // 2
    return big.crop((left, top, left + cw, top + hs))
