#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""text-image Mode 共享工具：布局加载、字体解析、中文换行与测量。

被 plan_text_image.py 与 render_text_image.py 共用，不单独执行。
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PIL import ImageFont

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
def load_layouts() -> dict:
    with open(LAYOUTS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def canvas_size(ratio: str) -> Tuple[int, int]:
    """按比例取画布像素。映射与 references/keyframe-generation-guide.md 保持一致。"""
    ratios = load_layouts()["canvas"]["ratios"]
    if ratio not in ratios:
        raise LayoutError(f"未知比例 {ratio}，可选：{', '.join(sorted(ratios))}")
    w, h = ratios[ratio]
    return int(w), int(h)


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) != 6:
        raise LayoutError(f"颜色必须是 #RRGGBB：{value}")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _split_font_ref(ref: str) -> Tuple[str, int]:
    """'/path/Songti.ttc#1' -> ('/path/Songti.ttc', 1)"""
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
    cfg = load_layouts()["fonts"]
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
    """按 layouts.json 的候选顺序解析字体路径；用户字体优先。"""
    cfg = load_layouts()["fonts"]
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


def tokenize(text: str) -> List[str]:
    """CJK 单字成 token；连续的拉丁字母/数字/词内符号合成一个 token。"""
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
        tokens = tokenize(para)
        cur: List[str] = []
        cur_w = 0.0
        for tok in tokens:
            w = font.getlength(tok)
            if cur and cur_w + w > max_width:
                if tok in CLOSERS:
                    # 避头：闭合标点跟着上一行走
                    cur.append(tok)
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
                    continue
                if cur and cur[-1] in OPENERS:
                    # 避尾：开括号挪到下一行
                    moved = cur.pop()
                    out.append("".join(cur))
                    cur, cur_w = [moved], font.getlength(moved)
                else:
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
            if w > max_width and not cur:
                # 超长单词硬切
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


def measure_fit(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> bool:
    """行尾闭合标点悬挂：判断能否放进一行时，不计入行尾标点的宽度。"""
    core = text
    while core and core[-1] in CLOSERS:
        core = core[:-1]
    return font.getlength(core) <= max_width


def wrap_paragraphs(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[List[str]]:
    """空行分段，段内按宽度换行。段落分隔不计入行数。"""
    return [
        wrap_text(para, font, max_width) if para.strip() else [""]
        for para in text.split("\n\n")
    ]


def block_metrics(block: dict, text: str, canvas_w: int, canvas_h: int) -> dict:
    """计算一个文字块在给定画布上的字号、行数与每行宽度。"""
    size_px = max(1, round(block["size_pct"] / 100.0 * canvas_h))
    font = load_font(block["font"], size_px)
    max_w = round(block.get("max_width_pct", 84) / 100.0 * canvas_w)
    paragraphs = wrap_paragraphs(text, font, max_w)
    lines = [ln for para in paragraphs for ln in para]
    widths = [font.getlength(line) for line in lines]
    return {
        "size_px": size_px,
        "size_pct": block["size_pct"],
        "font": block["font"],
        "max_width_px": max_w,
        "paragraphs": paragraphs,
        "lines": lines,
        "widths": widths,
        "line_count": len(lines),
    }


def block_by_role(layout: dict, role: str) -> Optional[dict]:
    for b in layout["blocks"]:
        if b["role"] == role:
            return b
    return None


def count_cjk(text: str) -> int:
    """可见字符数（去掉空白），用于字数估算与改稿建议。"""
    return len(re.sub(r"\s+", "", text))


def split_sentences(text: str) -> List[str]:
    """按句末标点切句，保留标点。"""
    parts = re.split(r"(?<=[。！？!?；;])", text)
    return [p.strip() for p in parts if p.strip()]
