#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文字层：把一块文字渲染成带描边、阴影、底条的精灵图，并按「墨迹包围盒」摆到画布上。

被 render_stock_video.py 使用，不单独执行。位置一律按墨迹包围盒对齐，所以
templates.json 里的百分比与参考视频实测值一致，不受字体度量影响。
"""
from __future__ import annotations

import math
from typing import List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from _sf_common import SpecError, color_rgb, load_font

Segment = Tuple[str, Tuple[int, int, int]]  # (文字, 颜色)
Line = List[Segment]


class Sprite:
    """裁到内容包围盒的 RGBA 精灵。锚点是文字块的对齐点；精灵左上角 = 锚点 + (dx, dy)。

    ink         墨迹包围盒 (left, top, right, bottom)，相对精灵左上角（不含描边和阴影）
    first_line  第一行墨迹的中心，相对精灵左上角；按首行定位的文字块用它
    """

    def __init__(self, img: Image.Image, anchor_dx: int, anchor_dy: int,
                 ink: Tuple[int, int, int, int] = (0, 0, 0, 0),
                 first_line: Tuple[float, float] = (0.0, 0.0)):
        self.img = img
        self.dx, self.dy = anchor_dx, anchor_dy
        self.ink = ink
        self.first_line = first_line
        self.role: Optional[str] = None  # 渲染文字块时记下字体角色与字号，供渲染前校验
        self.size_px = 0
        self.array: Optional[np.ndarray] = None

    def place(self, ax: int, ay: int) -> Tuple[int, int]:
        return ax + self.dx, ay + self.dy

    def ink_box(self, ax: int, ay: int) -> Tuple[int, int, int, int]:
        """摆好后，墨迹在画布上的包围盒。"""
        x, y = self.place(ax, ay)
        return x + self.ink[0], y + self.ink[1], x + self.ink[2], y + self.ink[3]

    def place_first_line(self, cx: int, cy: int) -> Tuple[int, int]:
        """让第一行墨迹的中心落在画布的 (cx, cy)，后面的行往下排；返回对应的锚点坐标。"""
        return round(cx - self.first_line[0] - self.dx), round(cy - self.first_line[1] - self.dy)


# 一个要摆到画布上的元素：(精灵, 锚点 x, 锚点 y, 整体不透明度)
Item = Tuple[Sprite, int, int, float]


def _silhouette(size, lines: List[Line], font, baseline0: int, pitch: int, starts: List[float],
                stroke: int, color: Tuple[int, int, int]) -> Image.Image:
    """用同一种颜色把整块字（含描边）按原位置再画一遍，用来做阴影。"""
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for k, line in enumerate(lines):
        x, baseline = starts[k], baseline0 + k * pitch
        for text, _ in line:
            draw.text((x, baseline), text, font=font, fill=color + (255,), anchor="ls",
                      stroke_width=stroke, stroke_fill=color + (255,))
            x += font.getlength(text)
    return layer


def render_block(lines: List[Line], role: str, size_px: int, style: dict, unit: int) -> Sprite:
    """渲染一块 1–N 行的文字。

    style 取自 templates.json：stroke_pct / shadow{color,opacity,blur_pct,dx_pct,dy_pct} /
    box{color,alpha,radius_em,pad_x_em,pad_y_em} / line_pitch。unit 是百分比的换算基准像素
    （画布高，或 size_basis=min_side 时的短边）。
    """
    if not lines:
        raise SpecError("render_block 收到空文字")
    font = load_font(role, size_px)
    stroke = round(style.get("stroke_pct", 0) / 100 * unit)
    stroke_col = color_rgb(style.get("stroke_color", "#14100C"))
    shadow = style.get("shadow")
    blur = round(shadow["blur_pct"] / 100 * unit) if shadow else 0
    sdx = round(shadow.get("dx_pct", 0) / 100 * unit) if shadow else 0
    sdy = round(shadow.get("dy_pct", 0) / 100 * unit) if shadow else 0
    box = style.get("box")
    pad_x = round(box["pad_x_em"] * size_px) if box else 0
    pad_y = round(box["pad_y_em"] * size_px) if box else 0
    pitch = round(style.get("line_pitch", 1.25) * size_px)

    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    pad = 4 + stroke * 2 + blur * 3 + max(abs(sdx), abs(sdy)) + max(pad_x, pad_y)
    advances = [sum(font.getlength(t) for t, _ in ln) for ln in lines]
    width = int(math.ceil(max(advances)))
    cw = width + 2 * pad
    chh = line_h + (len(lines) - 1) * pitch + 2 * pad
    align = style.get("align", "center")

    def line_start(k: int) -> float:
        """第 k 行的起笔 x。按排版宽度对齐（不是墨迹宽度），和剪辑软件里的居中一致。"""
        gap = width - advances[k]
        return pad + (gap / 2 if align == "center" else gap if align == "right" else 0.0)

    starts = [line_start(k) for k in range(len(lines))]
    fill = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    stroke_layer = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    first_top: Optional[float] = None  # 第一行墨迹的上沿……
    first_bottom: Optional[float] = None  # ……与下沿
    for k, line in enumerate(lines):
        x, baseline = starts[k], pad + ascent + k * pitch
        for text, col in line:
            if not text:
                continue
            if stroke:
                ImageDraw.Draw(stroke_layer).text(
                    (x, baseline), text, font=font, fill=col + (255,), anchor="ls",
                    stroke_width=stroke, stroke_fill=stroke_col + (255,))
            ImageDraw.Draw(fill).text((x, baseline), text, font=font, fill=col + (255,), anchor="ls")
            if k == 0:
                _l, top, _r, bottom = font.getbbox(text, anchor="ls")
                first_top = baseline + top if first_top is None else min(first_top, baseline + top)
                first_bottom = baseline + bottom if first_bottom is None else max(first_bottom, baseline + bottom)
            x += font.getlength(text)
    if first_top is None:
        raise SpecError("文字块第一行没有可见字符")
    ink = fill.getbbox()
    if ink is None:
        raise SpecError("文字块里没有可见字符")

    out = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    if box:
        rgba = color_rgb(style.get("box_color", "#A8A19D")) + (round(box["alpha"] * 255),)
        radius = round(box["radius_em"] * size_px)
        ImageDraw.Draw(out).rounded_rectangle(
            (ink[0] - pad_x, ink[1] - pad_y, ink[2] + pad_x, ink[3] + pad_y),
            radius=radius, fill=rgba)
    if shadow:
        sil = _silhouette((cw, chh), lines, font, pad + ascent, pitch, starts, stroke,
                          color_rgb(shadow["color"]))
        if blur:
            sil = sil.filter(ImageFilter.GaussianBlur(blur))
        sil.putalpha(sil.getchannel("A").point(lambda v: int(v * shadow["opacity"])))
        shifted = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
        shifted.paste(sil, (sdx, sdy))
        out = Image.alpha_composite(out, shifted)
    out = Image.alpha_composite(out, stroke_layer)
    out = Image.alpha_composite(out, fill)

    crop = out.getbbox() or (0, 0, cw, chh)
    x0, y0 = max(0, crop[0] - 1), max(0, crop[1] - 1)
    x1, y1 = min(cw, crop[2] + 1), min(chh, crop[3] + 1)
    # 锚点：横向取排版中心的 x（文字实际居中的位置），纵向取整块墨迹的中心（参考片的实测口径）
    cx, cy = pad + width / 2, (ink[1] + ink[3]) / 2
    crop_img = out.crop((x0, y0, x1, y1))
    sprite = Sprite(crop_img, round(x0 - cx), round(y0 - cy),
                    (ink[0] - x0, ink[1] - y0, ink[2] - x0, ink[3] - y0),
                    (cx - x0, (first_top + first_bottom) / 2 - y0))
    sprite.role, sprite.size_px = role, size_px
    return sprite


def tinted(sprite: Sprite, color: Tuple[int, int, int], opacity: float = 0.75) -> Sprite:
    """同形状同位置的纯色分身（RGB 换成 color，Alpha 按比例减淡），入场色散用。"""
    arr = sprite_array(sprite).copy()
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = (arr[..., 3].astype(np.float32) * opacity).astype(np.uint8)
    ghost = Sprite(sprite.img, sprite.dx, sprite.dy, sprite.ink, sprite.first_line)
    ghost.array = arr
    return ghost


def _over(dst: np.ndarray, src: np.ndarray, alpha: float) -> None:
    """把 src 以整体不透明度 alpha「叠」到同形状的 dst 上（都是直通 RGBA uint8）。"""
    sa = src[..., 3:4].astype(np.float32) * (alpha / 255.0)
    da = dst[..., 3:4].astype(np.float32) / 255.0
    oa = sa + da * (1.0 - sa)
    rgb = (src[..., :3].astype(np.float32) * sa
           + dst[..., :3].astype(np.float32) * da * (1.0 - sa))
    dst[..., :3] = np.where(oa > 1e-6, rgb / np.maximum(oa, 1e-6), 0).clip(0, 255).astype(np.uint8)
    dst[..., 3:4] = (oa * 255.0).clip(0, 255).astype(np.uint8)


def sprite_array(sprite: Sprite) -> np.ndarray:
    if sprite.array is None:
        sprite.array = np.asarray(sprite.img.convert("RGBA"))
    return sprite.array


def compose(w: int, h: int, items: Sequence[Tuple[Sprite, int, int, float]]) -> np.ndarray:
    """在透明画布上依次叠放精灵，返回 RGBA 帧。items: (精灵, 锚点 x, 锚点 y, 不透明度)。"""
    frame = np.zeros((h, w, 4), np.uint8)
    for sprite, ax, ay, alpha in items:
        if alpha <= 0.001:
            continue
        arr = sprite_array(sprite)
        x, y = sprite.place(ax, ay)
        sx0, sy0 = max(0, -x), max(0, -y)
        dx0, dy0 = max(0, x), max(0, y)
        dx1, dy1 = min(w, x + arr.shape[1]), min(h, y + arr.shape[0])
        if dx1 <= dx0 or dy1 <= dy0:
            continue
        region = arr[sy0:sy0 + (dy1 - dy0), sx0:sx0 + (dx1 - dx0)]
        _over(frame[dy0:dy1, dx0:dx1], region, min(1.0, alpha))
    return frame


def full_frame_sprite(img: Image.Image, w: int, h: int) -> Sprite:
    """把封面图按 cover 裁满画布，做成锚点在画布中心的整帧精灵。"""
    im = img.convert("RGB")
    scale = max(w / im.width, h / im.height)
    size = (max(w, round(im.width * scale)), max(h, round(im.height * scale)))
    im = im.resize(size, Image.LANCZOS)
    left, top = (im.width - w) // 2, (im.height - h) // 2
    cropped = im.crop((left, top, left + w, top + h)).convert("RGBA")
    return Sprite(cropped, -(w // 2), -(h // 2))


def fit_sprite(img: Image.Image, target_h: int, w: int, h: int) -> Sprite:
    """Logo：按目标高度等比缩放（不超过画布宽的 60%），锚点在图片中心。"""
    im = img.convert("RGBA")
    ratio = target_h / im.height
    if im.width * ratio > w * 0.6:
        ratio = w * 0.6 / im.width
    size = (max(1, round(im.width * ratio)), max(1, round(im.height * ratio)))
    im = im.resize(size, Image.LANCZOS)
    return Sprite(im, -(size[0] // 2), -(size[1] // 2))
