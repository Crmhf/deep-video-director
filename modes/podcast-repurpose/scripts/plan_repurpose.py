#!/usr/bin/env python3
"""播客转写稿 → 高光切片候选清单。

筛选口径移植自 OpenMontage podcast-repurpose pipeline：
  - 高光六类：精简洞见 / 反常识论断 / 情绪高点 / 交锋 / 实用建议 / 记得住的措辞
  - 四轴打分：独立成立 / 钩子强度 / 归属把握 / 平台适配

本脚本只做**可判定的部分**（长度、句子边界、口头禅、问句、平台适配），
语义质量（洞见、反常识、情绪）由文本模型判 —— 用主 skill 的
`node tools/text_call.js --prompt ...` 出分，再用 --scores 合进来。
**不假装脚本能判语义。**

输入转写稿格式：
  {"sections": [{"id": "s1", "text": "...", "start_seconds": 0, "end_seconds": 12,
                 "speaker": "主持人"}]}

用法：
  python3 plan_repurpose.py --transcript transcript.json --out clips.json --platform 9:16
  python3 plan_repurpose.py --transcript transcript.json --out clips.json --scores scores.json
"""
import argparse
import json
import os
import re
import sys

FILLERS = ["那个", "这个", "就是", "然后", "嗯", "呃", "啊", "其实吧", "对吧", "你知道吗"]
HOOK_PATTERNS = [
    (re.compile(r"[？?]$"), 1.0),                       # 问句
    (re.compile(r"(其实|真正|根本|从来|一定|必须|千万不要|最大的|第一)"), 0.8),
    (re.compile(r"^\s*(我|你|我们)"), 0.2),
]
STRONG_PUNCT = "。！？!?"


def split_sentences(text):
    parts = re.split(r"(?<=[。！？!?；;])", text)
    return [p.strip() for p in parts if p.strip()]


def filler_ratio(text):
    hits = sum(text.count(f) for f in FILLERS)
    return hits / max(len(text) / 10.0, 1.0)


def score_section(sec, platform, min_chars, max_chars):
    """可判定部分的打分，返回 (分数, 理由列表)。"""
    text = (sec.get("text") or "").strip()
    reasons = []
    if not text:
        return 0.0, ["空段"]

    n = len(text)
    if n < min_chars:
        reasons.append(f"太短（{n} 字）")
        length_fit = 0.2
    elif n > max_chars:
        reasons.append(f"太长（{n} 字）")
        length_fit = 0.4
    else:
        length_fit = 1.0

    # 句子边界：能独立成条的才叫独立
    sentences = split_sentences(text)
    if len(sentences) == 1 and n > max_chars:
        standalone = 0.3
        reasons.append("只有一句且偏长，脱离上下文可能听不懂")
    elif sentences and sentences[0][-1:] in STRONG_PUNCT:
        standalone = 1.0
    else:
        standalone = 0.6
        reasons.append("首句没有句末标点，开头可能依赖上下文")

    # 钩子：问句、强调词
    hook = 0.3
    for pat, w in HOOK_PATTERNS:
        if pat.search(text):
            hook = max(hook, w)
    if hook >= 0.8:
        reasons.append("含强调词/问句，适合做开头")

    # 口头禅密度
    fr = filler_ratio(text)
    if fr > 1.0:
        hook *= 0.5
        reasons.append(f"口头禅偏多（密度 {fr:.1f}）")

    # 平台适配：竖屏偏短，横屏可以长
    if platform in ("9:16", "1:1"):
        platform_fit = 1.0 if n <= 60 else 0.6
    else:
        platform_fit = 1.0 if n <= 120 else 0.7

    score = length_fit * 0.25 + standalone * 0.3 + hook * 0.25 + platform_fit * 0.2
    return round(score, 3), reasons


def main():
    ap = argparse.ArgumentParser(description="从播客转写稿里挑高光切片候选")
    ap.add_argument("--transcript", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--platform", default="9:16", help="9:16 / 1:1 / 16:9")
    ap.add_argument("--min-chars", type=int, default=18)
    ap.add_argument("--max-chars", type=int, default=120)
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--scores", default=None,
                    help="文本模型给的语义分（JSON：{\"section_id\": {\"insight\":0-1, ...}}）")
    args = ap.parse_args()

    if not os.path.exists(args.transcript):
        sys.exit(f"[plan_repurpose] 找不到转写稿：{args.transcript}")
    with open(args.transcript, encoding="utf-8") as f:
        tr = json.load(f)

    sections = tr.get("sections") or []
    if not sections:
        sys.exit("[plan_repurpose] 转写稿里没有 sections")

    extra = {}
    if args.scores:
        if not os.path.exists(args.scores):
            sys.exit(f"[plan_repurpose] 找不到语义分文件：{args.scores}")
        with open(args.scores, encoding="utf-8") as f:
            extra = json.load(f)

    cands = []
    for sec in sections:
        base, reasons = score_section(sec, args.platform, args.min_chars, args.max_chars)
        sem = extra.get(sec.get("id"), {})
        insight = float(sem.get("insight", 0))
        surprise = float(sem.get("surprise", 0))
        emotion = float(sem.get("emotion", 0))
        attribution = float(sem.get("attribution", 1.0))
        semantic = (insight * 0.4 + surprise * 0.25 + emotion * 0.2 + attribution * 0.15)
        total = round(base * 0.5 + semantic * 0.5, 3)
        cands.append({
            "id": sec.get("id"),
            "speaker": sec.get("speaker"),
            "text": (sec.get("text") or "").strip(),
            "start_seconds": sec.get("start_seconds"),
            "end_seconds": sec.get("end_seconds"),
            "duration_seconds": round(float(sec.get("end_seconds", 0))
                                      - float(sec.get("start_seconds", 0)), 3),
            "score": total,
            "heuristic_score": base,
            "semantic_score": round(semantic, 3),
            "reasons": reasons,
            "has_semantic_scores": bool(sem),
        })

    cands.sort(key=lambda c: c["score"], reverse=True)
    top = cands[:args.top]
    out = {
        "version": "1.0",
        "platform": args.platform,
        "source": os.path.abspath(args.transcript),
        "candidates": top,
        "rejected": cands[args.top:],
        "notes": [
            "语义分（洞见/反常识/情绪/归属）需要文本模型判；没有 --scores 时该部分按 0 计，"
            "排序只反映可判定特征。",
            "切片必须能脱离上下文独立成立 —— 挑完后自己再读一遍。",
        ],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    for c in top:
        print(f"[plan_repurpose] {c['id']}  分 {c['score']:.2f}  "
              f"{c['duration_seconds']:.0f}s  {c['text'][:24]}…")
    print(f"[plan_repurpose] 写出 {args.out}（{len(top)} 个候选，"
          f"另有 {len(cands) - len(top)} 个被刷掉）")


if __name__ == "__main__":
    main()
