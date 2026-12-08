#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规划层：选定模板 → 校验并拆解文案 → 排时间线 → 给每个镜头分配素材 → 写出 spec.json。

渲染（render_stock_video.py）只认 spec.json，所以文案、节奏、素材的决策都集中在这一步。

用法（在技能根目录执行）：
    # 只有主题：先拿写作任务单
    python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T2 --brief

    # T1 纯视频 + 固定文字（下方那一格是文章出处，@ 开头；只写名字会自动补 @）
    python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T1 --work 谋生与谋爱 \
        --title "谋生的路上，不抛弃良知\n谋爱的路上，不放弃尊严" \
        --body "人生的道路上，\n我们既要努力奋斗，创造美好的生活，" \
        --source "@文章出处" --clips a.mp4 --bgm 经典纯音乐

    # T2 纯视频 + 文字不断出来（一行一组；组内用 / 分行；每个 / 行用 | 标黄色关键词，| 前黄后白）
    python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T2 --work 低谷 \
        --lines-file 台词.txt --ratio 1:1 --clips mp4/down/皮卡 --bgm 中国风

    # T3 / T4 读台词：先规划（时长按字数估算）→ 配音 → 再规划一次（用真实时长）→ 渲染
    python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T3 --work 万象之窗 \
        --script-file 文案.txt --scenes scenes.json --logo logo.png --cover cover.jpg

文案里的换行可以直接写换行，也可以写成 \\n。--clips 可以是文件、目录或素材库里的场景目录，
重复写或用逗号分隔都可以；顺序就是镜头顺序。--scenes 按 scenes.json 里的场景顺序从素材库取片。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _sf_common import (  # noqa: E402
    MATERIAL_DIR,
    P,
    SpecError,
    canvas_size,
    default_fps,
    font_degraded,
    get_template,
    load_material_index,
    material_files,
    media_duration,
    pick_bgm,
    probe,
    resolve_asset,
)
from _sf_plan import (  # noqa: E402
    BRIEFS,
    IMAGE_EXTS,
    assign_shots,
    group_seconds,
    is_image,
    narration_lines,
    narration_timeline,
    parse_t1,
    parse_t2_groups,
    t2_shots,
    t2_timeline,
    t3_bounds,
    t4_bounds,
)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="规划素材成片：校验文案、排时间线、分配镜头，写出 spec.json")
    ap.add_argument("--template", required=True, choices=["T1", "T2", "T3", "T4"])
    ap.add_argument("--brief", action="store_true", help="只打印该模板的写作任务单")
    ap.add_argument("--work", help="作品名（决定产物目录）")
    # 文案
    ap.add_argument("--title", help="T1 主标题"), ap.add_argument("--body", help="T1 正文")
    ap.add_argument("--source", help="T1 文章出处（可选，@ 开头；只写名字会自动补 @）")
    ap.add_argument("--tag", dest="source", help=argparse.SUPPRESS)  # 旧参数名，等同 --source
    ap.add_argument("--text-file", help="T1 文案文件：空行分隔 标题 / 正文 / 文章出处")
    ap.add_argument("--lines", help="T2 台词：一组一行（组内用 / 分行，每行可用 | 标黄色关键词），组间用分号分隔")
    ap.add_argument("--lines-file", help="T2 台词文件：一组一行")
    ap.add_argument("--script", help="T3/T4 口播稿")
    ap.add_argument("--script-file", help="T3/T4 口播稿文件")
    # 画面
    ap.add_argument("--ratio", help="9:16 / 16:9 / 1:1 / 3:4 / 4:3，不写用模板默认")
    ap.add_argument("--clips", action="append", help="素材文件或目录，可重复；顺序即镜头顺序")
    ap.add_argument("--scenes", help="scenes.json：按场景顺序从素材库取片")
    ap.add_argument("--shuffle", action="store_true", help="T2：打乱素材顺序（可复现）")
    ap.add_argument("--clip-seconds", type=float, help="T2：素材切成固定秒数的小段；T3：单镜头上限")
    ap.add_argument("--min-take", type=float, help="T4：长镜头最短秒数")
    ap.add_argument("--transition", choices=["cut", "dissolve"], help="镜头之间的转场，不写用模板默认")
    ap.add_argument("--logo", help="T3：常驻 Logo 图片（PNG 透明底）")
    ap.add_argument("--cover", help="T3：片头封面图")
    ap.add_argument("--footer", help="T2：底部常驻小字，| 分隔两行，如「致敬|每一个追梦的人」")
    # 声音
    ap.add_argument("--bgm", help="BGM：文件路径 / 曲库名 / pool:曲库:N / none")
    ap.add_argument("--bgm-volume", type=float)
    ap.add_argument("--fit", choices=["video", "bgm"], help="T2：video=音乐迁就画面；bgm=画面迁就音乐")
    ap.add_argument("--voice", help="T3/T4：参考音频 .wav，或 builtin:音色名，或 none")
    ap.add_argument("--style", help="T3/T4：配音风格指令")
    ap.add_argument("--no-bgm", action="store_true")
    # 节奏
    ap.add_argument("--pace", type=float, default=1.0, help="T2：每组停留时长的倍率")
    ap.add_argument("--gap", type=float, help="T3/T4：句间停顿秒数")
    ap.add_argument("--duration", type=float, help="T1：没有 BGM 时用的成片秒数")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--dry-run", action="store_true", help="只打印方案，不写 spec.json")
    return ap.parse_args(argv)


def brief(tpl: dict) -> str:
    tid, line = tpl["id"], tpl.get("line") or {}
    limits = {
        "T1": "标题 ≤ 3 行、正文 ≤ 7 行、文章出处 ≤ 2 行；每行宽度不超过画面的 84%",
        "T2": f"每组 ≤ {line.get('max_lines')} 行、每行 ≤ {line.get('max_chars_per_line')} 字",
        "T3": f"每句 ≤ {line.get('max_lines')} 行字幕，超出会被按逗号拆句",
        "T4": f"每句 ≤ {line.get('max_lines')} 行字幕，超出会被按逗号拆句",
    }[tid]
    if tid == "T1":
        pace = "单镜头到底，不切镜；成片时长跟 BGM（15 秒曲库）"
    elif tid == "T2":
        pace = (f"每组停留 {tpl['pace']['min_seconds']}–{tpl['pace']['max_seconds']} 秒（按字数），"
                f"整组出现并带 {tpl['pace'].get('glitch_seconds', 0):g} 秒色散入场，"
                f"最后 {tpl['pace'].get('fade_out', 0):g} 秒淡出")
    elif tid == "T3":
        pace = (f"句间停顿 {tpl['timing']['gap']} 秒；一句一镜，"
                f"单镜头不超过 {tpl['background']['max_shot']} 秒")
    else:
        pace = (f"句间停顿 {tpl['timing']['gap']} 秒；长镜头至少 {tpl['background']['min_take']} 秒，"
                "切点只落在句首")
    audio = tpl["audio"]
    sound = (f"配音默认用 {audio.get('voice_ref')}，BGM 可选（曲库 bgm/{audio.get('bgm_pool')}）"
             if audio.get("narration") else f"无配音，BGM 来自 bgm/{audio.get('bgm_pool')}")
    return (f"【{tid} {tpl['name']}】写作任务单\n\n{BRIEFS[tid]}\n\n硬性限制：{limits}\n"
            f"节奏：{pace}\n声音：{sound}")


def read_file(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def unescape(text: Optional[str]) -> str:
    return text.replace("\\n", "\n") if text else ""


def collect_clips(opts: argparse.Namespace, work: str) -> List[str]:
    """把 --scenes 与 --clips 展开成素材路径列表：目录取其中的视频与图片，文件原样用。"""
    paths: List[str] = []
    if opts.scenes:
        data = json.loads(read_file(opts.scenes))
        if isinstance(data, dict):
            data = data.get("scenes", [])
        items = load_material_index()["items"]
        for item in data:
            scene, need = (item.get("scene"), int(item.get("need") or 3)) if isinstance(item, dict) else (item, 3)
            hits = [os.path.join(MATERIAL_DIR, rel) for rel, v in items.items()
                    if scene in (v.get("scenes") or [])][:need]
            if not hits:
                raise SpecError(f"素材库里没有场景「{scene}」：先用 fetch_materials.py 取材")
            paths += hits
    for group in opts.clips or []:
        for src in group.split(","):
            src = src.strip()
            if not src:
                continue
            real = resolve_asset(src, work)
            if real and os.path.isdir(real):
                paths += sorted(material_files(real) + [
                    os.path.join(real, n) for n in os.listdir(real) if is_image(n)])
            elif real and os.path.isfile(real):
                paths.append(real)
            else:
                raise SpecError(f"素材不存在：{src}")
    return paths


def build_spec(opts: argparse.Namespace, tpl: dict) -> Tuple[dict, List[str]]:
    tid, audio = tpl["id"], tpl["audio"]
    work = opts.work or os.environ.get("DVP_WORK") or f"素材成片-{tid}"
    ratio = opts.ratio or tpl["ratio_default"]
    cw, ch = canvas_size(ratio)
    notes: List[str] = []
    summary: List[str] = []

    # ---- 声音：先定 BGM，T1 / T2(--fit bgm) 的时长要跟着它走
    bgm_choice = None if opts.no_bgm else (opts.bgm or audio.get("bgm_pool"))
    bgm_min = (float(opts.duration or audio.get("duration") or 14.0) - 1.5) if tid == "T1" else 0.0
    bgm_path = pick_bgm(bgm_choice, work, opts.seed, bgm_min) if bgm_choice else None

    # ---- 文案与时间线
    text: Dict[str, str] = {}
    lines: List[dict] = []
    if tid == "T1":
        roles = [block["role"] for block in tpl["blocks"]]  # title / body / source
        if opts.text_file:
            parts = [b.strip("\n") for b in re.split(r"\n\s*\n", read_file(opts.text_file).strip())]
            values = dict(zip(roles, parts))
        else:
            values = {role: unescape(getattr(opts, role, None)) for role in roles}
        text = parse_t1(values, tpl, cw, ch)
        duration = round(float(opts.duration or audio.get("duration") or 14.0), 3)
        if bgm_path and media_duration(bgm_path) + 0.5 < duration:
            # 这首曲子比目标时长短：成片迁就曲子，避免片尾没有音乐
            duration = round(media_duration(bgm_path), 3)
            notes.append(f"这首 BGM 只有 {duration:.1f} 秒，成片时长跟着改为 {duration:.1f} 秒；"
                         f"要保持原时长请用 --bgm 指定一首更长的曲子")
    elif tid == "T2":
        raw = read_file(opts.lines_file) if opts.lines_file else (opts.lines or "").replace(";", "\n")
        groups = parse_t2_groups(raw, tpl, cw, ch, notes)
        scale = opts.pace
        if (opts.fit or audio.get("bgm_fit")) == "bgm" and bgm_path:
            base = sum(group_seconds(g["chars"], tpl["pace"]) for g in groups) * opts.pace
            target = media_duration(bgm_path) - tpl["pace"]["lead_in"] - tpl["pace"]["tail"]
            scale = max(0.5, min(2.0, target / base)) * opts.pace
            notes.append(f"成片迁就 BGM：每组停留缩放为 {scale / opts.pace:.2f} 倍")
        lines = t2_timeline(groups, tpl, scale)
        duration = round(lines[-1]["end"] + tpl["pace"]["tail"], 3)
    else:
        raw = read_file(opts.script_file) if opts.script_file else (opts.script or "")
        sents = narration_lines(raw, tpl, cw, ch, notes)
        lines, estimated = narration_timeline(sents, tpl, work)
        if estimated:
            notes.append("配音还没生成，句长按字数估算：先跑 tts_voiceover.py，再重新规划一次")
        duration = round(lines[-1]["end"] + tpl["timing"]["tail"], 3)

    # ---- 镜头
    clips = collect_clips(opts, work)
    if not clips:
        raise SpecError("没有背景素材：用 --clips / --scenes 提供，或先用 fetch_materials.py 取材")
    transition = opts.transition or tpl["background"]["transition"]
    if tid == "T1":
        if len(clips) > 1:
            notes.append(f"T1 是单镜头，只用了第一条素材：{os.path.basename(clips[0])}")
        short = not is_image(clips[0]) and probe(clips[0])["duration"] + 0.05 < duration
        shots = [{"start": 0.0, "end": duration, "path": clips[0], "offset": 0.0,
                  "loop": short, "still": is_image(clips[0])}]
        transition = "cut"
    elif tid == "T2":
        shots = t2_shots(clips, duration, opts.clip_seconds or 0, opts.shuffle, opts.seed or 0, notes)
    elif tid == "T3":
        bounds = t3_bounds(lines, duration, tpl["timing"]["gap"], opts.clip_seconds or tpl["background"]["max_shot"])
        shots = assign_shots(bounds, clips, long_take=False, notes=notes)
    else:
        bounds = t4_bounds(lines, duration, tpl["timing"]["gap"], opts.min_take or tpl["background"]["min_take"])
        shots = assign_shots(bounds, clips, long_take=True, notes=notes)

    # ---- 配音 / Logo / 封面 / 页脚
    voice = None
    if audio.get("narration"):
        ref = opts.voice or audio.get("voice_ref")
        if ref and ref != "none":
            if ref.startswith("builtin:"):
                voice = {"builtin": ref.split(":", 1)[1], "ref": None}
            else:
                real = resolve_asset(ref, work)
                if not os.path.isfile(real):
                    raise SpecError(f"参考音频不存在：{ref}")
                voice = {"builtin": None, "ref": real}
            voice.update(style=opts.style or audio.get("voice_style", ""),
                         volume=audio.get("narration_volume", 1.0))
        else:
            notes.append("本片不做配音（--voice none）")
    logo = cover = footer = None
    if opts.logo and "logo" not in tpl:
        notes.append(f"{tid} 模板没有常驻 Logo 的位置，--logo 已忽略")
    elif opts.logo:
        real = resolve_asset(opts.logo, work)
        if not os.path.isfile(real):
            raise SpecError(f"Logo 不存在：{opts.logo}")
        logo = {"path": real, **{k: tpl["logo"][k] for k in ("height_pct", "top_pct", "right_pct")}}
    if opts.cover:
        real = resolve_asset(opts.cover, work)
        if not os.path.isfile(real):
            raise SpecError(f"封面不存在：{opts.cover}")
        cover = {"path": real, "seconds": tpl["cover"]["seconds"], "fade_out": tpl["cover"]["fade_out"]}
    if tid == "T3" and not cover:
        notes.append("没给片头封面（--cover），直接进第一个镜头")
    if opts.footer:
        footer = {"lines": [s.strip() for s in opts.footer.split("|") if s.strip()]}
        if len(footer["lines"]) != len(tpl["footer"]["lines"]):
            raise SpecError("页脚要两行，用 | 分隔，例如：致敬|每一个追梦的人")

    if tid == "T2" and font_degraded("song_bold"):
        notes.append("系统没装宋体，T2 的粗宋体已用粗黑体代替（见 text-style-guide.md 的字体安装）")

    spec = {
        "mode": "stock-footage-video", "template": tid, "work": work,
        "canvas": {"ratio": ratio, "width": cw, "height": ch, "fps": default_fps()},
        "duration": duration,
        "background": {"mode": tpl["background"]["mode"], "transition": transition,
                       "transition_seconds": tpl["background"].get("transition_seconds", 0.5),
                       "shots": shots},
        "text": text, "lines": lines, "logo": logo, "cover": cover, "footer": footer,
        "voice": voice,
        "bgm": {"path": bgm_path, "volume": opts.bgm_volume or audio.get("bgm_volume", 0.2),
                "fade_in": 0.6, "fade_out": 1.5 if voice else 2.0},
        "notes": notes, "output": "",
    }

    # ---- 给人看的方案摘要
    summary.append(f"【{tid} {tpl['name']}】{cw}x{ch} · {duration:.1f} 秒 · {len(shots)} 个镜头")
    if tid == "T1":
        for block in tpl["blocks"]:
            role = block["role"]
            if text.get(role):
                summary.append(f"  [{block.get('label', role)}] " + " / ".join(text[role].split("\n")))
    else:
        summary.append(f"  {len(lines)} 句台词")
        for ln in lines[:4]:
            tail = f"（估算）" if ln.get("estimated") else ""
            summary.append(f"   {ln['start']:5.1f}–{ln['end']:5.1f}s  {ln['text']}{tail}")
        if len(lines) > 4:
            summary.append(f"   … 共 {len(lines)} 句")
    if tid == "T1":
        summary.append(f"  镜头：单镜头 {os.path.basename(shots[0]['path'])}")
    else:
        summary.append("  镜头：" + " → ".join(f"{s['start']:.1f}" for s in shots[:12]) +
                       (" …" if len(shots) > 12 else ""))
    summary.append("  BGM：" + (os.path.basename(bgm_path) if bgm_path else "无"))
    if voice:
        summary.append("  配音：" + (f"克隆 {os.path.basename(voice['ref'])}" if voice.get("ref")
                                   else f"内置音色 {voice['builtin']}"))
    for n in notes:
        summary.append(f"  ！{n}")
    return spec, summary


def main(argv: Optional[List[str]] = None) -> int:
    opts = parse_args(argv)
    tpl = get_template(opts.template)
    if opts.brief:
        print(brief(tpl))
        return 0
    try:
        spec, summary = build_spec(opts, tpl)
        print("\n".join(summary))
        if opts.dry_run:
            print("\n（dry-run：未写 spec.json）")
            return 0
        out_dir = P.temp_dir(spec["work"])
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "spec.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        print(f"\nspec：{path}")
        return 0
    except SpecError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
