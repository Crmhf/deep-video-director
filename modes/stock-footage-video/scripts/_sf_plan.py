#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规划层的纯函数：文案拆解、时间线、镜头分配。被 plan_stock_video.py 使用，不单独执行。"""
from __future__ import annotations

import json
import math
import os
import random
import re
from typing import Dict, List, Tuple

from _sf_common import (
    P,
    SpecError,
    basis_px,
    load_font,
    probe,
    split_sentences,
    visible_len,
    wrap_text,
)

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
TRAILING_PUNCT = "。！？!?；;，,、 "
Segment = Tuple[str, bool]  # (文字, 是否关键词)
BRIEFS = {
    "T1": "一句对仗式主标题（两行、每行 ≤ 14 字）+ 一段 3–6 行的正文（每行 ≤ 18 字）+ 可选的文章出处"
          "（@ 开头，一到两行）。文字全程静止，所以每一行都要能独立读懂。出处只写用户给出的真实来源，"
          "没有就留空，不要编造署名。",
    "T2": "一句接一句的独白，30–40 组；每组 1 行 4–10 字，最多两行。每行开头 2–4 字是黄色关键词，写作时就把它想好（规划时用 | 标出）。开头一组是献词（如「谨以此片/献给 蛰伏蓄力的你」），结尾一组落在金句上。",
    "T3": "口播稿 12–20 句，每句 6–14 字，句句推进一个信息点（是什么 → 好在哪 → 痛点 → 方案 → "
          "行动号召）。首句点题，末句是行动号召。",
    "T4": "口播稿 8–14 句，每句 6–14 字的个人感悟，层层递进，句间留白；不喊口号，像自言自语。",
}


def is_image(path: str) -> bool:
    return path.lower().endswith(IMAGE_EXTS)


# ---------------------------------------------------------------- T1：固定文字

def parse_t1(values: Dict[str, str], tpl: dict, cw: int, ch: int) -> Dict[str, str]:
    """T1 的三个文字块（键是模板里的 role：title / body / source）：按像素宽度换行，
    超过行数上限直接报错（不压缩字号）。

    块在模板里给了 prefix（文章出处的 @）时，第一行还没带前缀的就补上；其余各行不动。
    """
    text = {block["role"]: (values.get(block["role"]) or "").strip() for block in tpl["blocks"]}
    for block in tpl["blocks"]:
        role = block["role"]
        if block.get("required") and not text[role]:
            raise SpecError(f"T1 必须提供{block.get('label', role)}（--{role} 或 --text-file）")
    for block in tpl["blocks"]:
        role = block["role"]
        value = text[role]
        if not value:
            continue
        prefix = block.get("prefix")
        if prefix and not value.startswith(prefix):
            text[role] = value = prefix + value.lstrip("＠")
        font = load_font(block["font"], basis_px(block["size_pct"], cw, ch))
        max_w = round(block["max_width_pct"] / 100 * cw)
        lines: List[str] = []
        for seg in value.split("\n"):
            lines += wrap_text(seg, font, max_w) if seg.strip() else [""]
        if len(lines) > block["max_lines"]:
            raise SpecError(
                f"{block.get('label', role)}实际 {len(lines)} 行，超过上限 {block['max_lines']} 行："
                f"删字或拆行，不压缩字号")
        text[role] = "\n".join(lines)
    return text


# ---------------------------------------------------------------- T2：文字不断出来

def parse_t2_groups(raw: str, tpl: dict, cw: int, ch: int, notes: List[str]) -> List[dict]:
    """T2：文件里一行是一组；组内用 / 分行，每个 / 行可以用 | 标关键词（| 前黄色，后面白色）。

        把暂时的|失意/当成|人生的失败   → 两行，「把暂时的」「当成」是黄色
        谨以此片|/献给|蛰伏蓄力的你     → 整行都是关键词时 | 后面留空
        秦琼|曾落魄卖马                 → 单行

    一组里要么每一行都标，要么都不标。没标的自动标第一行的开头（4 字以内整行，否则前 2 字），
    并提示确认。一行太长会按像素宽度自动折行，折出来的行沿用原来的颜色。
    """
    cfg = tpl["line"]
    font = load_font(cfg["font"], basis_px(cfg["size_pct"], cw, ch, cfg.get("size_basis", "height")))
    max_w = round(cfg["max_width_pct"] / 100 * cw)
    groups: List[dict] = []
    for n, row in enumerate(raw.splitlines(), 1):
        row = row.strip().replace("｜", "|").replace("／", "/")
        if not row or row.startswith("#"):
            continue
        parts = [p.strip() for p in row.split("/")]
        if not all(parts):
            raise SpecError(f"第 {n} 行里有空的 / 分段：{row}")
        marked = ["|" in p for p in parts]
        if any(marked) and not all(marked):
            raise SpecError(f"第 {n} 行要么每一行都用 | 标关键词，要么都不标：{row}")
        rows: List[Tuple[str, str]] = []  # 每个折行前的行：(黄色关键词, 白字)
        auto = False
        for i, part in enumerate(parts):
            if not marked[i]:
                if i == 0:
                    kw = part if visible_len(part) <= 4 else part[:2]
                    notes.append(f"第 {n} 行「{part}」没标关键词，自动标成「{kw}」，请确认")
                else:
                    kw = ""
                auto = True
                rows.append((kw, part[len(kw):]))
                continue
            kw, _, rest = (x.strip() for x in part.partition("|"))
            if not (kw or rest) or "|" in rest:
                raise SpecError(f"第 {n} 行的 | 两侧至少要有一边有字，且每行只能有一个 |：{row}")
            rows.append((kw, rest))
        seg_lines: List[List[Segment]] = []
        for kw, rest in rows:
            text = kw + rest
            pos = 0
            wrapped = wrap_text(text, font, max_w)
            if len(wrapped) > 1:
                notes.append(f"第 {n} 行「{text}」太长，自动折成「{wrapped[0]} / {''.join(wrapped[1:])}」；"
                             f"想断在别处就用 / 指定")
            for ln in wrapped:
                cut = min(pos + len(ln), len(kw))  # 前 len(kw) 个字是黄色
                segs: List[Segment] = []
                if cut > pos:
                    segs.append((text[pos:cut], True))
                if pos + len(ln) > cut:
                    segs.append((text[max(pos, cut):pos + len(ln)], False))
                seg_lines.append(segs)
                pos += len(ln)
        flat = "".join(text for segs in seg_lines for text, _ in segs)
        if len(seg_lines) > cfg["max_lines"]:
            raise SpecError(
                f"第 {n} 行「{flat}」需要 {len(seg_lines)} 行，超过 {cfg['max_lines']} 行上限：拆成两组或删字")
        groups.append({"raw": row, "text": flat, "lines": seg_lines,
                       "chars": visible_len(flat), "auto_kw": auto})
    if not groups:
        raise SpecError("T2 文案为空：用 --lines 或 --lines-file 提供一组一行的台词")
    return groups


def group_seconds(chars: int, pace: dict) -> float:
    return min(pace["max_seconds"], max(pace["min_seconds"],
                                        pace["base_seconds"] + pace["seconds_per_char"] * chars))


def t2_timeline(groups: List[dict], tpl: dict, pace_scale: float) -> List[dict]:
    p = tpl["pace"]
    t = p["lead_in"]
    out: List[dict] = []
    for i, g in enumerate(groups):
        dur = group_seconds(g["chars"], p) * pace_scale
        out.append({"id": i + 1, "text": g["text"], "lines": g["lines"], "chars": g["chars"],
                    "start": round(t, 3), "end": round(t + dur, 3)})
        t += dur
    return out


# ---------------------------------------------------------------- T3 / T4：读台词

CLAUSE_ENDS = "。！？!?；;，,、：:"
SENT_ENDS = "。！？!?；;"


def narration_lines(raw: str, tpl: dict, cw: int, ch: int, notes: List[str]) -> List[str]:
    """口播稿按逗号级子句切行；相邻的短子句合并到不超过 merge_chars 字（参考视频的字幕就是这样：5–13 字一行）。"""
    cfg = tpl["line"]
    font = load_font(cfg["font"], basis_px(cfg["size_pct"], cw, ch))
    max_w = round(cfg["max_width_pct"] / 100 * cw)
    merge_chars = int(tpl["timing"].get("merge_chars", 14))

    def fits(sent: str, max_lines: int) -> bool:
        return len(wrap_text(sent.rstrip(TRAILING_PUNCT), font, max_w)) <= max_lines

    clauses: List[str] = []
    for para in raw.splitlines():
        for cl in re.split(r"(?<=[。！？!?；;，,、：:])", para.strip()):
            if cl.strip():
                clauses.append(cl.strip())
    out: List[str] = []
    cur = ""
    for cl in clauses:
        if not cur:
            cur = cl
        elif (cur[-1] in SENT_ENDS or visible_len(cur + cl) > merge_chars
              or not fits(cur + cl, 1)):
            out.append(cur)
            cur = cl
        else:
            cur += cl
    if cur:
        out.append(cur)
    for ln in out:
        if not fits(ln, cfg["max_lines"]):
            raise SpecError(f"这句放不进 {cfg['max_lines']} 行字幕，请在合适位置断句：{ln}")
    if not out:
        raise SpecError("口播稿为空：用 --script 或 --script-file 提供")
    return out


def load_tts_timeline(work: str) -> Dict[int, dict]:
    """读配音脚本写出的 <作品>/temp/audio/timeline.json；没有就返回空。"""
    path = os.path.join(P.temp_dir(work), "audio", "timeline.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return {int(x["id"]): x for x in json.load(f) if x.get("id") is not None}


def narration_timeline(sents: List[str], tpl: dict, work: str) -> Tuple[List[dict], bool]:
    """有真实配音时长就用真实值，否则按字数估算；返回 (时间线, 是否估算)。"""
    timing = tpl["timing"]
    tts = load_tts_timeline(work)
    t = timing["lead_in"]
    out: List[dict] = []
    estimated = False
    for i, sent in enumerate(sents, 1):
        got = tts.get(i)
        if got and got.get("text") == sent and got.get("duration"):
            dur, audio = float(got["duration"]), got.get("file")
        else:
            dur, audio, estimated = visible_len(sent) / timing["chars_per_second"], None, True
        out.append({"id": i, "text": sent, "display": sent.rstrip(TRAILING_PUNCT),
                    "start": round(t, 3), "end": round(t + dur, 3),
                    "duration": round(dur, 3), "audio": audio, "estimated": not audio})
        t += dur + timing["gap"]
    return out, estimated


# ---------------------------------------------------------------- 镜头

def t3_bounds(lines: List[dict], duration: float, gap: float, max_shot: float) -> List[float]:
    """T3：一句一镜；台词长于 max_shot 时再按时间均分。"""
    cuts = [0.0] + [max(0.0, ln["start"] - gap / 2) for ln in lines[1:]] + [duration]
    out: List[float] = []
    for a, b in zip(cuts, cuts[1:]):
        out.append(a)
        if b - a > max_shot:
            k = math.ceil((b - a) / max_shot)
            out += [round(a + (b - a) * i / k, 3) for i in range(1, k)]
    out.append(duration)
    return out


def t4_bounds(lines: List[dict], duration: float, gap: float, min_take: float) -> List[float]:
    """T4：长镜头；切点只落在台词句首，且离上一个切点至少 min_take 秒。"""
    cuts = [0.0]
    for ln in lines[1:]:
        c = ln["start"] - gap / 2
        if c - cuts[-1] >= min_take:
            cuts.append(round(c, 3))
    cuts.append(duration)
    return cuts


def assign_shots(bounds: List[float], clips: List[str], long_take: bool, notes: List[str]) -> List[dict]:
    """按切点顺序消耗素材。素材比镜头短时：T3 循环补足，T4 用完就切到下一条。"""
    if not clips:
        raise SpecError("没有背景素材：用 --clips / --scenes 提供，或先用 fetch_materials.py 取材")
    infos = [probe(c) for c in clips]
    shots: List[dict] = []
    warned = False
    ci = 0
    for a, b in zip(bounds, bounds[1:]):
        cur = a
        while b - cur > 0.05:
            k = ci % len(clips)
            still = is_image(clips[k])
            avail = float("inf") if still else infos[k]["duration"]
            offset = 0.0
            if ci >= len(clips):
                if not warned:
                    notes.append(f"素材只有 {len(clips)} 条，不够用，已从头循环")
                    warned = True
                if not still:  # 复用时换个起点，避免每次都一样
                    offset = round(infos[k]["duration"] * 0.3, 3)
                    avail = max(0.5, avail - offset)
            take = b - cur
            loop = False
            if avail + 0.05 < take:
                if long_take and b - (cur + avail) >= 1.0:
                    take = avail  # 这条用完还剩 1 秒以上，才值得切到下一条
                else:
                    loop = True  # 剩得不多了：循环这一条铺满，免得片尾闪一个零点几秒的镜头
            shots.append({"start": round(cur, 3), "end": round(cur + take, 3), "path": clips[k],
                          "offset": offset, "loop": loop, "still": still})
            cur += take
            ci += 1
    return shots


def t2_shots(clips: List[str], duration: float, clip_seconds: float, shuffle: bool,
             seed: int, notes: List[str]) -> List[dict]:
    """T2 的背景跟着素材走：整条按顺序用，或切成固定秒数的小段，直到铺满成片时长。"""
    if not clips:
        raise SpecError("没有背景素材：用 --clips / --scenes 提供，或先用 fetch_materials.py 取材")
    pieces: List[Tuple[str, float]] = []
    for c in clips:
        d = float("inf") if is_image(c) else probe(c)["duration"]
        if clip_seconds and d != float("inf"):
            pieces += [(c, min(clip_seconds, d - i * clip_seconds))
                       for i in range(max(1, math.ceil(d / clip_seconds)))]
        else:
            pieces.append((c, d))
    if shuffle:
        random.Random(seed).shuffle(pieces)
    shots: List[dict] = []
    t, i = 0.0, 0
    while duration - t > 0.05:
        if i >= len(pieces) and len(shots) == len(pieces):
            notes.append(f"素材总时长不够 {duration:.1f} 秒，已从头循环")
        path, d = pieces[i % len(pieces)]
        take = duration - t if d == float("inf") else min(d, duration - t)
        shots.append({"start": round(t, 3), "end": round(t + take, 3), "path": path,
                      "offset": 0.0, "loop": False, "still": is_image(path)})
        t += take
        i += 1
    return shots
