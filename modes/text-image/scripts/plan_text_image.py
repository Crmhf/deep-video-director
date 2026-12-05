#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按用户输入决定图文视频的展示方式（布局）与文字（层级拆解）。

三种输入形态：
  1. 成稿文案   --text / --file   → 直接拆层级、选布局、校验行数
  2. 半成稿要点 同上              → 同上，缺失角色给出补写建议
  3. 只有主题   --brief "需求"     → 输出写作任务单（各角色字数/行数/语气约束）

输出：终端决策报告；--spec 写规格草稿；--json 写机器可读报告。
脚本只做可测量的决定（结构、行数、字号、时长、背景约束），不改写用户原意。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ti_common import (  # noqa: E402
    MIN_FONT_PCT,
    LayoutError,
    block_by_role,
    block_metrics,
    canvas_size,
    count_cjk,
    load_font,
    load_layouts,
    measure_fit,
    split_sentences,
)

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL_DIR = os.path.dirname(os.path.dirname(MODE_DIR))

sys.path.insert(0, os.path.join(SKILL_DIR, "config"))
import paths as P  # noqa: E402  (config/paths.py)

# ---------------------------------------------------------------- 角色标记

MARKERS: Dict[str, List[str]] = {
    "title": ["标题：", "标题:", "title:", "TITLE:", "# "],
    "body": ["正文：", "正文:", "内容：", "内容:", "body:"],
    "quote": ["金句：", "金句:", "引言：", "引言:", "quote:", "> "],
    "sign": ["署名：", "署名:", "出处：", "出处:", "sign:"],
    "brand": ["品牌：", "品牌:", "角标：", "角标:", "brand:"],
}

SIGN_PATTERNS = [
    r"^@\S",
    r"^——\s*\S",
    r"^--\s*\S",
    r"^Copyright\b",
    r"^版权",
    r"^文[/／]\s*\S",
    r"^作者[:：]",
]

# 地点署名：短、含间隔号或取景括号、且没有句末标点（如「杭州·西湖（白堤取景）」）
LOCATION_SIGN = re.compile(r"[·•]")
LOCATION_TAIL = re.compile(r"[（(].{0,8}(取景|拍摄|实拍|摄于|出镜|机位)[）)]$")
QUOTE_WRAPS = [("「", "」"), ("“", "”"), ("《", "》"), ("『", "』")]

# 判断句特征词：用于在无标记时识别「标题感」
JUDGEMENT_WORDS = [
    "是", "不是", "就是", "才是", "不如", "胜过", "决定", "从来", "永远", "本无",
    "无绝对", "并非", "只", "才", "越", "便", "终", "皆", "莫", "别",
]

# ---------------------------------------------------------------- 布局契约

# required：缺了就不该选；optional：有则加分；slots：布局实际拥有的块
LAYOUT_CONTRACT: Dict[str, dict] = {
    "L1": {"required": ["body"], "optional": [], "duration": (8, 14), "bg": ["dark", "mid"],
           "body_paragraphs": (2, 5), "body_paragraphs_ideal": 3},
    "L2": {"required": ["title", "body"], "optional": ["sign"], "duration": (8, 12), "bg": ["mid", "dark"],
           "title_lines": (1, 2), "title_stagger": True},
    "L3": {"required": ["title", "body", "quote"], "optional": ["sign"], "duration": (9, 14), "bg": ["mid", "dark"],
           "title_lines": (1, 1)},
    "L4": {"required": ["title", "body"], "optional": [], "duration": (5, 8), "bg": ["contrast", "mid", "bright"],
           "title_lines": (1, 2)},
    "L5": {"required": ["title", "body", "quote"], "optional": ["brand"], "duration": (6, 12), "bg": ["dark"],
           "title_lines": (1, 2)},
    "L6": {"required": ["quote"], "optional": [], "duration": (5, 12), "bg": ["mid", "bright", "contrast"],
           "quote_lines": (1, 2)},
    "L7": {"required": ["title", "body"], "optional": ["sign"], "duration": (9, 15), "bg": ["mid", "dark"],
           "title_lines": (1, 1), "body_lines": (4, 5)},
}

BG_LABELS = {
    "dark": "偏暗（星空、夜景、阴影）",
    "mid": "中低亮度（阴天、黄昏、雾）",
    "bright": "偏亮（雪、正午天空）",
    "contrast": "明暗对比强（云海、海浪、逆光）",
    "unknown": "未指定",
}


# ---------------------------------------------------------------- 输入解析

def normalize(text: str) -> List[str]:
    """按换行切段；单段时再按句末标点切句。"""
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n")]
    lines = [ln for ln in lines if ln]
    if len(lines) == 1:
        sents = split_sentences(lines[0])
        if len(sents) > 1:
            return sents
    return lines


def strip_marker(line: str) -> Tuple[Optional[str], str]:
    for role, keys in MARKERS.items():
        for k in keys:
            if line.startswith(k):
                return role, line[len(k):].strip()
    return None, line


def is_sign_line(line: str) -> bool:
    if any(re.search(p, line, re.IGNORECASE) for p in SIGN_PATTERNS):
        return True
    if line.endswith(("。", "！", "？", "；", ".", "!", "?", ";")):
        return False
    if count_cjk(line) > 18:
        return False
    return bool(LOCATION_SIGN.search(line) or LOCATION_TAIL.search(line))


def is_quote_wrapped(line: str) -> bool:
    return any(line.startswith(a) and line.endswith(b) and len(line) > 2 for a, b in QUOTE_WRAPS)


def is_antithesis(segs: List[str]) -> bool:
    """两句短句且长度接近 → 对仗金句（L6）。"""
    if len(segs) != 2:
        return False
    na, nb = count_cjk(segs[0]), count_cjk(segs[1])
    if na == 0 or nb == 0 or max(na, nb) > 22:
        return False
    return abs(na - nb) / max(na, nb) <= 0.35


def is_parallel(lines: List[str]) -> bool:
    """3–5 段短句、长度接近 → 排比独白（L1），不提炼金句。"""
    if not 3 <= len(lines) <= 5:
        return False
    ns = sorted(count_cjk(x) for x in lines)
    if ns[0] == 0 or ns[-1] > 22:
        return False
    median = ns[len(ns) // 2]
    return ns[-1] <= 2.0 * median


def clean_sign(line: str) -> str:
    return re.sub(r"^(——|--)\s*", "", line).strip()


def looks_like_title(line: str) -> bool:
    n = count_cjk(line)
    if n == 0 or n > 20:
        return False
    if line.endswith(("。", ".", "！", "!", "？", "?", "；", ";")):
        return False
    return True


def detect_roles(text: str, opts: argparse.Namespace) -> dict:
    """把输入拆成 brand / title / body(段落列表) / quote / sign(行列表)。"""
    lines = normalize(text)
    roles: Dict[str, object] = {"brand": None, "title": None, "body": [], "quote": None, "sign": []}
    explicit: Dict[str, List[str]] = {}
    content: List[str] = []
    sign_lines: List[str] = []

    for raw in lines:
        role, body = strip_marker(raw)
        if role:
            explicit.setdefault(role, []).append(body)
            continue
        if is_sign_line(raw):
            sign_lines.append(clean_sign(raw))
            continue
        content.append(raw)

    for role, items in explicit.items():
        if role == "sign":
            sign_lines = items + sign_lines
        elif role == "brand":
            roles["brand"] = items[0]
        elif role == "body":
            roles["body"] = items
        else:
            roles[role] = items[0]

    if opts.brand:
        roles["brand"] = opts.brand
    if opts.sign:
        sign_lines = [opts.sign]

    if explicit:
        # 有显式标记：剩余未标记内容并入正文，不做结构推断
        if content:
            roles["body"] = list(roles["body"]) + content  # type: ignore[arg-type]
    elif content:
        if len(content) == 1 and count_cjk(content[0]) <= 22:
            # 全文只有一句短句 → 极简金句
            roles["quote"] = content[0]
        elif is_antithesis(content):
            # 两句长度接近的短句 → 对仗金句
            roles["quote"] = content[0] + "\n" + content[1]
        elif is_parallel(content):
            # 排比独白：全部作为正文段落
            roles["body"] = content
        else:
            rest = content[:]
            title_idx = next((i for i, x in enumerate(content) if looks_like_title(x)), None)
            if title_idx is not None and len(content) > 1:
                roles["title"] = rest.pop(title_idx)
            if rest and is_quote_wrapped(rest[-1]):
                roles["quote"] = rest.pop()
            elif roles["title"] is not None and len(rest) == 2:
                # 标题 + 一段正文 + 一句明显更短的收束 → 金句
                mid, last = rest[0], rest[-1]
                if count_cjk(last) <= 26 and count_cjk(mid) >= 1.3 * count_cjk(last):
                    roles["quote"] = rest.pop()
            roles["body"] = rest

    roles["sign"] = sign_lines
    return roles


# ---------------------------------------------------------------- 文字整形

STAGGER_SEPS = "，；、,;、 　"
QUOTE_SEPS = "；;，,、"


def balanced_split(text: str, seps: str, font, max_w: int) -> Optional[Tuple[str, str]]:
    """在候选分隔符后切成两行，要求两行都不超宽（行尾标点悬挂），返回最均衡的一组。"""
    cands: List[Tuple[float, str, str]] = []
    for i, ch in enumerate(text[:-1]):
        if ch not in seps:
            continue
        a, b = text[:i + 1], text[i + 1:]
        if not b.strip():
            continue
        if measure_fit(a, font, max_w) and measure_fit(b, font, max_w):
            cands.append((abs(font.getlength(a) - font.getlength(b)), a, b))
    if not cands:
        return None
    cands.sort(key=lambda c: c[0])
    return cands[0][1], cands[0][2]


def shape_title_for_stagger(title: str, font, max_w: int) -> Tuple[str, Optional[str]]:
    """L2 标题需要两行错落：先按分隔符做最均衡切分，再退化到中点硬切。"""
    if "\n" in title:
        return title, None
    parts = balanced_split(title, STAGGER_SEPS, font, max_w)
    if parts:
        return parts[0] + "\n" + parts[1], None
    if font.getlength(title) <= max_w:
        return title, "标题只有一行，L2 的错落效果需要两行；可补一句或改用 L4"
    mid = max(1, len(title) // 2)
    return title[:mid] + "\n" + title[mid:], "标题没有合适的分隔符，已按字数中点硬切，建议改成语义分行"


def shape_quote_two_lines(quote: str, font, max_w: int) -> Tuple[str, Optional[str]]:
    if "\n" in quote:
        return quote, None
    parts = balanced_split(quote, QUOTE_SEPS, font, max_w)
    if parts:
        return parts[0] + "\n" + parts[1], None
    return quote, None


def shape_body(paras: List[str], layout_id: str) -> str:
    """段落之间用空行（段落间距），段内换行用单换行。"""
    if layout_id == "L1":
        return "\n\n".join(paras)
    return "\n".join(paras)


def derive_missing(role: str, roles: dict) -> Tuple[Optional[str], Optional[str]]:
    """布局缺某个必需角色时，尝试从正文里派生，并标记需确认。"""
    body: List[str] = list(roles["body"])  # type: ignore[arg-type]
    if role == "quote" and len(body) >= 2:
        return body.pop(), "把正文最后一句提为金句"
    if role == "title" and body:
        cand = min(body, key=count_cjk)
        if looks_like_title(cand):
            body.remove(cand)
            return cand, "把最短的一句提为标题"
    return None, None


# ---------------------------------------------------------------- 打分

def fit_layout(roles: dict, layout_id: str, opts: argparse.Namespace) -> dict:
    layouts = load_layouts()["layouts"]
    layout = layouts[layout_id]
    contract = LAYOUT_CONTRACT[layout_id]
    ratio = opts.ratio or layout.get("ratio") or load_layouts()["canvas"]["default_ratio"]
    try:
        cw, ch = canvas_size(ratio)
    except LayoutError:
        cw, ch = canvas_size(load_layouts()["canvas"]["default_ratio"])
        ratio = load_layouts()["canvas"]["default_ratio"]

    work = {
        "title": roles["title"],
        "body": list(roles["body"]),  # type: ignore[arg-type]
        "quote": roles["quote"],
        "sign": list(roles["sign"]),  # type: ignore[arg-type]
        "brand": roles["brand"],
    }
    notes: List[str] = []
    derived: Dict[str, str] = {}
    dropped: List[str] = []
    assignment: Dict[str, str] = {}
    overflow: Dict[str, Tuple[int, int]] = {}

    needs_tb = "title" in contract["required"] and "body" in contract["required"]
    antithesis_pair = False

    # 只有对仗两句、而布局需要「标题 + 正文」时，拆成上下两句
    if (needs_tb and work["quote"] and not work["title"] and not work["body"]):
        qlines = str(work["quote"]).split("\n")
        if len(qlines) == 2:
            work["title"], work["body"] = qlines[0], [qlines[1]]
            work["quote"] = None
            antithesis_pair = True
            derived["title"] = "对仗上句"
            derived["body"] = "对仗下句"
            notes.append("把对仗两句拆成「上句标题 + 下句正文」（需用户确认）")
    # 只有两段正文、而布局需要「标题 + 正文」时，上句当标题
    elif needs_tb and not work["title"] and not work["quote"] and len(work["body"]) == 2:
        work["title"] = work["body"][0]  # type: ignore[index]
        work["body"] = [work["body"][1]]  # type: ignore[index]
        derived["title"] = "正文第一段"
        notes.append("把第一段提为标题、第二段作为正文（需用户确认）")

    for role in contract["required"]:
        if work.get(role):
            continue
        val, how = derive_missing(role, work)
        if val:
            work[role] = val
            derived[role] = how  # type: ignore[assignment]
            notes.append(f"缺 {role}：{how}（需用户确认）")
        else:
            notes.append(f"缺 {role}，该布局无法成立")

    # 布局整形（按真实字体宽度切行）
    def _font_and_width(role: str):
        b = block_by_role(layout, role)
        if not b:
            return None, 0
        px = max(1, round(b["size_pct"] / 100.0 * ch))
        return load_font(b["font"], px), round(b.get("max_width_pct", 84) / 100.0 * cw)

    if work["title"]:
        t = str(work["title"])
        if layout_id == "L2":
            tfont, tmax = _font_and_width("title")
            t, note = shape_title_for_stagger(t, tfont, tmax)
            if note:
                notes.append(note)
        assignment["title"] = t

    if work["body"]:
        assignment["body"] = shape_body(list(work["body"]), layout_id)  # type: ignore[arg-type]

    if work["quote"]:
        q = str(work["quote"])
        qfont, qmax = _font_and_width("quote")
        qmax_lines = layout.get("max_lines", {}).get("quote")
        if qmax_lines == 2 and qfont is not None:
            # 上限 2 行时优先在分隔符处均衡切分，避免自动换行切断语义
            if layout_id == "L6":
                q, _ = shape_quote_two_lines(q, qfont, qmax)
            else:
                parts = balanced_split(q, QUOTE_SEPS, qfont, qmax)
                if parts:
                    q = parts[0] + "\n" + parts[1]
        assignment["quote"] = q

    if work["sign"]:
        assignment["sign"] = "\n".join(work["sign"])  # type: ignore[arg-type]

    if work["brand"] and block_by_role(layout, "brand"):
        assignment["brand"] = str(work["brand"])

    # 布局没有对应块的角色 → 必须丢弃
    for role in ("title", "body", "quote", "sign", "brand"):
        if assignment.get(role) and not block_by_role(layout, role):
            dropped.append(role)
            assignment.pop(role)

    # 行数与字号校验
    wrapped: Dict[str, dict] = {}
    for role, text in assignment.items():
        block = block_by_role(layout, role)
        if not block or not text:
            continue
        m = block_metrics(block, text, cw, ch)
        wrapped[role] = m
        max_lines = layout.get("max_lines", {}).get(role)
        if max_lines and m["line_count"] > max_lines:
            overflow[role] = (m["line_count"], max_lines)

    # ---- 计分
    score = 0
    reasons: List[str] = []
    missing = [r for r in contract["required"] if not assignment.get(r)]
    if not missing:
        score += 40
    else:
        score -= 40 * len(missing)
        for role in missing:
            reasons.append(f"缺必需角色 {role}")
    for role in contract["optional"]:
        if assignment.get(role):
            score += 12
            reasons.append(f"带 {role}（加分）")
    for role in derived:
        if assignment.get(role):
            score -= 10
            reasons.append(f"{role} 是派生出来的（{derived[role]}），不是用户原文结构")
    for role in dropped:
        score -= 25
        reasons.append(f"{role} 无处安放，需丢弃")
    for role, (n, mx) in overflow.items():
        score -= 45
        reasons.append(f"{role} 排成 {n} 行，超上限 {mx} 行")

    if layout_id == "L1":
        n = len(work["body"])  # type: ignore[arg-type]
        lo, hi = contract["body_paragraphs"]
        ideal = contract["body_paragraphs_ideal"]
        if lo <= n <= hi:
            score += 8
            reasons.append(f"正文 {n} 段，落在 L1 段数范围")
        if n != ideal:
            score -= 4
            reasons.append(f"L1 典型为 {ideal} 段，当前 {n} 段")
    if layout_id == "L7" and work["body"]:
        n = len(work["body"])  # type: ignore[arg-type]
        lo, hi = contract["body_lines"]
        if lo <= n <= hi:
            score += 10
            reasons.append(f"正文 {n} 行，契合 L7 长文")
        else:
            score -= 8
            reasons.append(f"L7 适合 {lo}–{hi} 行正文，当前 {n} 行")

    if opts.ratio and opts.ratio != layout.get("ratio"):
        score -= 6
        reasons.append(f"参考比例为 {layout.get('ratio')}，用户要 {opts.ratio}")
    elif not opts.ratio:
        score += 3

    if opts.bg and opts.bg != "unknown":
        if opts.bg in contract["bg"]:
            score += 6
            reasons.append(f"背景 {BG_LABELS[opts.bg]} 与该布局匹配")
        else:
            score -= 8
            reasons.append(f"背景 {BG_LABELS[opts.bg]} 不在该布局建议范围（{'/'.join(contract['bg'])}）")

    if antithesis_pair:
        if layout_id == "L6":
            score += 15
            reasons.append("对仗两句正是 L6 的形态")
        elif layout_id == "L4":
            score += 5
            reasons.append("对仗两句可上下对置")
        elif layout_id in ("L2", "L7"):
            score -= 8
            reasons.append("该布局期待「标题 + 解释」，对仗两句会破坏错落/长文结构")

    d_lo, d_hi = contract["duration"]
    dur = opts.duration
    if dur:
        if d_lo <= dur <= d_hi:
            score += 4
        else:
            score -= 6
            reasons.append(f"该布局建议 {d_lo}–{d_hi} 秒，用户要 {dur} 秒")

    feasible = (
        not overflow
        and not dropped
        and all(assignment.get(r) for r in contract["required"])
    )
    return {
        "layout": layout_id,
        "name": layout["name"],
        "ratio": ratio,
        "canvas": {"width": cw, "height": ch},
        "score": score,
        "feasible": feasible,
        "assignment": assignment,
        "wrapped": wrapped,
        "derived": derived,
        "dropped": dropped,
        "overflow": overflow,
        "notes": notes,
        "reasons": reasons,
        "duration_range": (d_lo, d_hi),
    }


# ---------------------------------------------------------------- 建议

def suggest_duration(roles: dict, fit: dict) -> float:
    chars = sum(count_cjk(str(v)) for v in fit["assignment"].values())
    read = chars / 5.0 + 2.0
    d_lo, d_hi = fit["duration_range"]
    if fit["layout"] == "L5":
        read = max(read, 4.5)
    return round(min(max(read, d_lo), d_hi) * 2) / 2.0


def revision_advice(fit: dict, roles: dict) -> List[str]:
    tips: List[str] = []
    for role, (n, mx) in fit["overflow"].items():
        text = fit["assignment"][role]
        tips.append(
            f"{role} 排成 {n} 行，上限 {mx} 行：删掉最不重要的一句，或换行数更多的布局（不要压字号）"
        )
        if role == "body":
            tips.append(f"    当前 {role} 共 {count_cjk(text)} 字，可删约 {max(1, (n - mx) * 8)} 字")
    for role in fit["dropped"]:
        tips.append(f"{role} 在该布局没有位置：换布局，或确认可以删掉这段文字")
    if fit["layout"] == "L7" and fit["assignment"].get("body"):
        n = len(fit["assignment"]["body"].split("\n"))
        if n < 4:
            tips.append(f"L7 需要 4–5 行正文，当前 {n} 行：补写，或改用 L2 / L3")
    if fit["layout"] == "L1":
        n = len(fit["assignment"].get("body", "").split("\n\n"))
        if n != 3:
            tips.append(f"L1 典型三段，当前 {n} 段：合并或补写一段，段数差异过大时换布局")
    return tips


# ---------------------------------------------------------------- 写作任务单

BRIEF_KEYWORDS = [
    (("品牌", "账号", "logo", "Logo", "角标", "公众号", "栏目"), "L5", "有品牌角标、需要分步揭示"),
    (("对仗", "口诀", "两句", "对句", "短句"), "L6", "对仗/口诀式短句"),
    (("长文", "散文", "一段话", "抒情", "长文案"), "L7", "长文案 + 地点/版权署名"),
    (("金句", "收束", "总结", "点题"), "L3", "主题 + 解释 + 收束金句"),
    (("署名", "出处", "地点", "作者"), "L2", "观点 + 解释 + 出处"),
    (("独白", "情绪", "心情", "感受"), "L1", "无标题的独白短句"),
    (("判断", "结论", "对比", "反差"), "L4", "一句判断 + 一句结论"),
]

ROLE_BRIEF = {
    "title": "标题：1 行（≤18 字），黄色，判断句或名词短语，不加句号",
    "body": "正文：2–3 行，每行 12–24 字，白色，承载解释，不重复标题",
    "quote": "金句：1–2 行，每行 ≤14 字，收束全片，不重复正文",
    "sign": "署名：1 行（@账号 / 地点 / 作者），最小字号",
    "brand": "角标：品牌名或 logo 图片，顶部居中",
}


def build_brief(request: str, opts: argparse.Namespace) -> dict:
    layouts = load_layouts()["layouts"]
    hits: List[Tuple[str, str]] = []
    for keys, lid, why in BRIEF_KEYWORDS:
        if any(k in request for k in keys):
            hits.append((lid, why))
    if opts.brand or opts.brand_image:
        if not any(h[0] == "L5" for h in hits):
            hits.insert(0, ("L5", "提供了品牌角标"))
    if not hits:
        hits = [("L3", "最通用的四层结构"), ("L2", "观点 + 解释 + 出处"), ("L7", "长文案")]
    seen: List[str] = []
    cands = []
    for lid, why in hits:
        if lid in seen:
            continue
        seen.append(lid)
        layout = layouts[lid]
        contract = LAYOUT_CONTRACT[lid]
        roles = contract["required"] + contract["optional"]
        cands.append({
            "layout": lid,
            "name": layout["name"],
            "why": why,
            "ratio": layout.get("ratio"),
            "duration": contract["duration"],
            "background": BG_LABELS.get(contract["bg"][0], contract["bg"][0]),
            "roles": {r: ROLE_BRIEF[r] for r in roles if r in ROLE_BRIEF},
            "max_lines": layout.get("max_lines", {}),
        })
    return {
        "mode": "brief",
        "request": request,
        "candidates": cands,
        "rules": [
            "一支作品只用一种布局、一种黄色、最多两种字体（一衬线一黑体）",
            "文案超限时改稿，不压缩字号（字号不得低于画布高度 1.8%）",
            "文字只有两种动态：全程静止，或整块延迟淡入",
            "写完后用 --text 回灌本脚本校验行数与字号，再进入渲染",
        ],
    }


# ---------------------------------------------------------------- 规格草稿

def build_spec(fit: dict, roles: dict, opts: argparse.Namespace) -> dict:
    work = opts.work or "未命名图文"
    duration = opts.duration or suggest_duration(roles, fit)
    text = {r: fit["assignment"].get(r) for r in ("brand", "title", "body", "quote", "sign")}
    return {
        "work": work,
        "layout": fit["layout"],
        "canvas": {
            "ratio": fit["ratio"],
            "width": fit["canvas"]["width"],
            "height": fit["canvas"]["height"],
            "fps": load_layouts()["canvas"]["fps"],
        },
        "duration": duration,
        "text": text,
        "brand_image": opts.brand_image,
        "background": {"type": "video", "path": None, "still_zoom": False},
        "bgm": {"path": None, "volume": 0.25},
        "fade": {"video_in": 0.5, "video_out": 0.8, "audio_in": 1.5, "audio_out": 2.0},
        "overrides": {},
        # 成片落在作品目录（绝对路径）。留成相对路径时会按作品目录解析。
        "output": os.path.join(P.work_dir(work), f"{work}-成片-v{P.next_version(work)}.mp4"),
    }


# ---------------------------------------------------------------- 报告

def render_report(roles: dict, fits: List[dict], best: dict, opts: argparse.Namespace) -> str:
    out: List[str] = []
    out.append("=" * 60)
    out.append("输入拆解")
    out.append("=" * 60)
    labels = {"brand": "角标", "title": "标题", "body": "正文", "quote": "金句", "sign": "署名"}
    for role in ("brand", "title", "quote"):
        v = roles.get(role)
        if v:
            out.append(f"  {labels[role]}：{v}")
    if roles.get("body"):
        for i, p in enumerate(roles["body"], 1):  # type: ignore[arg-type]
            out.append(f"  正文{i}：{p}")
    if roles.get("sign"):
        for s in roles["sign"]:  # type: ignore[arg-type]
            out.append(f"  署名：{s}")
    if not any(roles.get(k) for k in ("title", "body", "quote", "sign", "brand")):
        out.append("  （未识别到可用文字）")

    out.append("")
    out.append("=" * 60)
    out.append(f"推荐布局：{best['layout']} {best['name']}（{best['score']} 分，"
               f"{'可行' if best['feasible'] else '需改稿'}）")
    out.append("=" * 60)
    out.append(f"  画布：{best['ratio']} → {best['canvas']['width']}x{best['canvas']['height']}")
    out.append(f"  建议时长：{opts.duration or suggest_duration(roles, best)} 秒"
               f"（布局建议 {best['duration_range'][0]}–{best['duration_range'][1]} 秒）")
    for r in best["reasons"]:
        out.append(f"  · {r}")
    for n in best["notes"]:
        out.append(f"  ! {n}")

    out.append("")
    out.append("排版结果（按真实字体换行后）")
    for role in ("brand", "title", "body", "quote", "sign"):
        t = best["assignment"].get(role)
        if not t:
            continue
        m = best["wrapped"].get(role)
        paras = m["paragraphs"] if m else [t.split("\n")]
        n_lines = m["line_count"] if m else sum(len(x) for x in paras)
        size = f"，{m['size_px']}px / {m['size_pct']}% 高" if m else ""
        out.append(f"  [{labels[role]}] {n_lines} 行{size}")
        for pi, para in enumerate(paras):
            if pi:
                out.append("      ── 段落间距 ──")
            for ln in para:
                out.append(f"      {ln}")

    tips = revision_advice(best, roles)
    if tips:
        out.append("")
        out.append("改稿建议（不压缩字号）")
        for t in tips:
            out.append(f"  - {t}")

    alts = [f for f in fits if f["layout"] != best["layout"]][:2]
    if alts:
        out.append("")
        out.append("备选布局")
        for a in alts:
            flag = "可行" if a["feasible"] else "需改稿"
            out.append(f"  {a['layout']} {a['name']}（{a['score']} 分，{flag}）")
            for r in a["reasons"][:3]:
                out.append(f"      · {r}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="按输入决定图文视频的布局与文字层级")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--text", help="用户给的成稿文案")
    src.add_argument("--file", help="从文件读取文案")
    src.add_argument("--brief", help="用户只给主题/需求，输出写作任务单")
    ap.add_argument("--brand", help="品牌角标文字")
    ap.add_argument("--brand-image", help="品牌 logo 图片路径")
    ap.add_argument("--sign", help="署名，覆盖自动识别")
    ap.add_argument("--ratio", help="画布比例，如 9:16 / 3:4")
    ap.add_argument("--duration", type=float, help="时长（秒）")
    ap.add_argument("--bg", default="unknown", choices=list(BG_LABELS), help="背景亮度特征")
    ap.add_argument("--layout", help="强制使用某个布局，如 L3")
    ap.add_argument("--work", help="作品名，用于生成输出路径")
    ap.add_argument("--spec", help="把规格草稿写到该路径")
    ap.add_argument("--json", help="把决策报告写到该路径")
    ap.add_argument("--quiet", action="store_true", help="只输出 JSON 路径与错误")
    opts = ap.parse_args()

    try:
        if opts.brief:
            brief = build_brief(opts.brief, opts)
            if opts.json:
                with open(opts.json, "w", encoding="utf-8") as f:
                    json.dump(brief, f, ensure_ascii=False, indent=2)
            if not opts.quiet:
                print("=" * 60)
                print(f"写作任务单：{opts.brief}")
                print("=" * 60)
                for c in brief["candidates"]:
                    print(f"\n{c['layout']} {c['name']} —— {c['why']}")
                    print(f"  比例 {c['ratio']}｜时长 {c['duration'][0]}–{c['duration'][1]} 秒｜背景 {c['background']}")
                    for role, desc in c["roles"].items():
                        print(f"    {desc}")
                    print(f"    行数上限 {c['max_lines']}")
                print("\n硬规则")
                for r in brief["rules"]:
                    print(f"  - {r}")
            return 0

        text = opts.text
        if opts.file:
            with open(opts.file, "r", encoding="utf-8") as f:
                text = f.read()
        if not text or not text.strip():
            print("输入为空", file=sys.stderr)
            return 2

        roles = detect_roles(text, opts)
        layouts = load_layouts()["layouts"]
        ids = [opts.layout] if opts.layout else list(layouts.keys())
        fits = [fit_layout(roles, lid, opts) for lid in ids]
        fits.sort(key=lambda f: (f["feasible"], f["score"]), reverse=True)
        best = fits[0]

        spec = build_spec(best, roles, opts)
        if opts.spec:
            os.makedirs(os.path.dirname(os.path.abspath(opts.spec)), exist_ok=True)
            with open(opts.spec, "w", encoding="utf-8") as f:
                json.dump(spec, f, ensure_ascii=False, indent=2)
        if opts.json:
            with open(opts.json, "w", encoding="utf-8") as f:
                json.dump({"roles": roles, "best": best, "all": fits, "spec": spec},
                          f, ensure_ascii=False, indent=2)
        if not opts.quiet:
            print(render_report(roles, fits, best, opts))
            if opts.spec:
                print(f"\n规格草稿已写入：{opts.spec}")
        return 0 if best["feasible"] else 1
    except LayoutError as e:
        print(f"布局错误：{e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
