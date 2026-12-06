#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""装框视频决策层：按用户输入选布局、推导三段几何、用真实字体校验行数与上下区是否装得下。

用法：
    python3 plan_framed_video.py --title "徐新谈投资" --subtitle "创业不要犹豫" \
        --brand "VCA" --brand-sub "投资分析师" --tagline "学投资大咖风采" \
        --credit "素材来源：网络" --aspect 3:2 --subject videos/主体.mp4 \
        --work 作品名 [--spec <作品名>/temp/spec.json]

    # 只有主体视频，先看几何与可用布局
    python3 plan_framed_video.py --subject videos/主体.mp4 --aspect auto

不做的事：不改写用户文案。超限时只给改稿建议（最多能放几个字），不自动压缩字号。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _fv_common import (  # noqa: E402
    LayoutError,
    block_lines,
    canvas_size,
    compute_geometry,
    count_cjk,
    get_layout,
    load_config,
    resolve_aspect,
)

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(SKILL_DIR, "config"))
import paths as P  # noqa: E402


def probe(path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-show_entries", "format=duration", "-of", "json", path],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise LayoutError(f"ffprobe 失败：{out.stderr.strip()}")
    data = json.loads(out.stdout)
    s = (data.get("streams") or [{}])[0]
    return {"width": int(s.get("width", 0)), "height": int(s.get("height", 0)),
            "duration": float(data.get("format", {}).get("duration", 0) or 0)}


def choose_layout(text: Dict[str, Optional[str]]) -> tuple:
    """返回 (布局 id, 理由, 备选列表)。"""
    has = lambda k: bool(text.get(k))  # noqa: E731
    bottom = [k for k in ("brand", "brand_sub", "tagline", "credit") if has(k)]
    if not bottom:
        return "F4", "下区没有任何文字，选只有上标题的 F4", ["F1", "F2", "F3"]
    if has("tagline"):
        return "F2", "有品牌标识 + 标语，选带完整品牌区的 F2", ["F3"]
    if has("brand"):
        if has("credit"):
            return ("F3", "有标识但无标语，选 F3；注意 F3 没有 credit 块，"
                    "来源需并入 brand_sub 或改用 F2", ["F2"])
        return "F3", "有品牌标识、无标语，选只放标识的 F3", ["F2"]
    return "F1", "下区只有来源/署名，选下区只放右下角小字的 F1", ["F4", "F2"]


def check_layout(layout_id: str, text: Dict[str, Optional[str]], cw: int, ch: int,
                 aspect: float, cfg: dict) -> dict:
    """用真实字体测量，返回几何、行数与问题列表。"""
    layout = get_layout(layout_id)
    geo = compute_geometry(cw, ch, aspect, float(layout.get("top_ratio", 0.5)))
    problems: List[str] = []
    notes: List[str] = []

    for band in ("top", "bottom"):
        rect_h = geo["top_h"] if band == "top" else geo["bottom_h"]
        stack = 0
        for block in layout["blocks"]:
            if block["band"] != band:
                continue
            value = text.get(block["role"])
            if not value:
                continue
            if block.get("align_v"):
                continue  # 独立锚点块不占堆叠高度
            lines = block_lines(block, value, cw, ch)
            if not lines:
                continue
            max_lines = (layout.get("max_lines") or {}).get(block["role"])
            if max_lines and len(lines) > max_lines:
                problems.append(
                    f"{block['role']} 需要 {len(lines)} 行，超过 {layout_id} 上限 {max_lines} 行"
                )
            line_gap = round(block.get("line_gap_pct", 0.8) / 100.0 * ch)
            heights = [ln["ink"][3] - ln["ink"][1] for ln in lines]
            item_h = sum(heights) + line_gap * (len(lines) - 1)
            if stack:
                stack += round(block.get("gap_before_pct", 0) / 100.0 * ch)
            stack += item_h
            # 每行最多能放几个字（供改稿参考）
            em = block["size_pct"] / 100.0 * ch
            max_w = block.get("max_width_pct", 92) / 100.0 * cw
            notes.append(
                f"{band}/{block['role']}：字号 {block['size_pct']}%（{round(em)}px），"
                f"每行最多约 {int(max_w // em)} 字，实际 {count_cjk(value)} 字 / {len(lines)} 行"
            )
        pad = round((layout.get("band_stack") or {}).get(band, {}).get("pad_pct", 0) / 100.0 * ch)
        if stack and stack + 2 * pad > rect_h:
            problems.append(
                f"{band} 区文字堆叠 {stack}px + 边距 {pad * 2}px 超过该区高度 {rect_h}px："
                f"缩短文案或换主体比例（主体越扁，上下区越高）"
            )
    return {"layout": layout_id, "name": layout["name"], "geo": geo,
            "problems": problems, "notes": notes}


def main() -> int:
    ap = argparse.ArgumentParser(description="装框视频布局决策与校验")
    ap.add_argument("--title")
    ap.add_argument("--subtitle")
    ap.add_argument("--brand")
    ap.add_argument("--brand-sub")
    ap.add_argument("--tagline")
    ap.add_argument("--credit")
    ap.add_argument("--aspect", default="auto", help="16:9 / 4:3 / 3:2 / 1:1 / auto")
    ap.add_argument("--subject", help="主体视频路径（用于 auto 比例与时长）")
    ap.add_argument("--work", help="作品名（写入 spec）")
    ap.add_argument("--spec", help="把骨架规格写到这个路径")
    ap.add_argument("--layout", help="强制指定布局 F1–F4")
    ap.add_argument("--canvas", default=None, help="画布，如 1080x1920；默认 9:16")
    opts = ap.parse_args()

    cfg = load_config()
    if opts.canvas:
        cw, ch = (int(v) for v in opts.canvas.lower().split("x"))
    else:
        cw, ch = canvas_size(cfg["canvas"]["default_ratio"])

    text = {"title": opts.title, "subtitle": opts.subtitle, "brand": opts.brand,
            "brand_sub": opts.brand_sub, "tagline": opts.tagline, "credit": opts.credit}

    src = {"width": 0, "height": 0, "duration": 0.0}
    if opts.subject:
        path = opts.subject if os.path.isabs(opts.subject) else os.path.abspath(opts.subject)
        if not os.path.exists(path):
            print(f"[错误] 主体视频不存在：{opts.subject}", file=sys.stderr)
            return 2
        src = probe(path)

    try:
        aspect = resolve_aspect(opts.aspect, src["width"], src["height"])
    except LayoutError as e:
        print(f"[错误] {e}", file=sys.stderr)
        return 2

    if opts.layout:
        chosen, reason, alts = opts.layout, "用户指定", []
    else:
        chosen, reason, alts = choose_layout(text)

    print("=" * 60)
    print(f"推荐布局：{chosen} {get_layout(chosen)['name']}　理由：{reason}")
    if alts:
        print(f"备选：{', '.join(alts)}")
    print(f"画布 {cw}x{ch} · 主体比例 {aspect:.4f} · 主体素材 "
          f"{src['width']}x{src['height']} / {src['duration']:.2f}s")
    print("=" * 60)

    result = check_layout(chosen, text, cw, ch, aspect, cfg)
    g = result["geo"]
    print(f"三段几何：上区 {g['top_h']}px（{g['top_pct']}%）· "
          f"主体区 {g['subject_h']}px（{g['subject_pct']}%）· "
          f"下区 {g['bottom_h']}px（{g['bottom_pct']}%）")
    for n in result["notes"]:
        print(f"  · {n}")
    for p in result["problems"]:
        print(f"  ✗ {p}")
    if not result["problems"]:
        print("  ✓ 行数、字号与上下区高度全部满足")

    if opts.spec:
        work = opts.work or "未命名装框视频"
        spec = {
            "work": work,
            "layout": chosen,
            "canvas": {"ratio": cfg["canvas"]["default_ratio"], "width": cw, "height": ch},
            "duration": round(src["duration"], 3) if src["duration"] else None,
            "subject": {"path": opts.subject or "", "aspect": opts.aspect,
                        "fit": "cover", "start": 0, "keep_audio": True, "audio_volume": 1.0},
            "text": {k: v for k, v in text.items() if v},
            "subtitles": {},
            "bgm": {},
            "fade": {"video_in": 0, "video_out": 0, "audio_in": 0, "audio_out": 0},
            "text_fade": {"start": 0, "duration": 0},
            "overrides": {},
            "output": "",
        }
        out = opts.spec if os.path.isabs(opts.spec) else os.path.abspath(opts.spec)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        print(f"\n骨架规格已写入 {out}（subject.path / bgm / output 需补全）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
