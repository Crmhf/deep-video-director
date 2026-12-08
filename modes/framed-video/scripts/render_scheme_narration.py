#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「方案二 H2 文字解说」渲染装框视频：主体视频 + 我的解说。

方案一（H1）只做包装；方案二在同一套装框上再加一层「我的解说」：
主体播到需要解释的地方就插一段解说，解说配黄字字幕（压在主体原字幕的那条位置上，
把原来的字幕盖住）。解说时画面可以：

  freeze   定住画面（拍照：快门声 + 白闪 + 缓慢推近），主体音频停掉，解说完继续播
  photo    定住的画面换成一张照片（同样有快门声 + 白闪）
  video    定住的画面换成另一段视频（快门声 + 白闪当转场标记）
  overlay  画面照常播，解说叠在上面，主体原声压低到 16% 当背景

freeze/photo/video 会**占掉**主体的时间（那一段被替换掉），overlay 不占时间。

流程分两步：
  1. 先做「解说层」中间片：主体分段 + 解说块拼接 + 黄字字幕烧进主体区
  2. 再套上方案一的上下区与标题（复用 render_framed_video.build_command）

用法：
    python3 render_scheme_narration.py --scheme ../schemes/H2-文字解说.json \\
        --plan <plan.json> --outdir <输出目录> [--narration-dir <解说音频目录>]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL = os.path.dirname(os.path.dirname(MODE_DIR))
WORK = "/tmp/fv_narration"

REPLACE_KINDS = ("freeze", "photo", "video")


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fv = load("_fv_common", os.path.join(HERE, "_fv_common.py"))
rv = load("render_framed_video", os.path.join(HERE, "render_framed_video.py"))

from PIL import Image, ImageDraw  # noqa: E402


# ---------------------------------------------------------------- 小工具

def probe(path: str) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=index,codec_type,width,height,r_frame_rate,sample_rate,channels",
         "-show_entries", "format=duration", "-of", "json", path],
        capture_output=True, text=True)
    data = json.loads(out.stdout)
    info = {"width": 0, "height": 0, "fps": 0.0, "duration": 0.0,
            "has_audio": False, "sample_rate": 44100, "channels": 2}
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video" and not info["width"]:
            info["width"] = int(s.get("width", 0))
            info["height"] = int(s.get("height", 0))
            num, _, den = (s.get("r_frame_rate") or "0/1").partition("/")
            try:
                info["fps"] = float(num) / float(den or 1)
            except (ValueError, ZeroDivisionError):
                info["fps"] = 0.0
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True
            info["sample_rate"] = int(s.get("sample_rate", 44100) or 44100)
            info["channels"] = int(s.get("channels", 2) or 2)
    info["duration"] = float(data.get("format", {}).get("duration", 0) or 0)
    return info


def esc_filter_path(path: str) -> str:
    return path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


# ---------------------------------------------------------------- 解说字幕

def wrap_narration(text: str, size_px: int, max_width_px: int) -> List[str]:
    """把解说词排成若干行。

    先按标点切成小句，再把能装下的小句拼成一行——尽量断在标点上，
    不要在「只问｜人心」这种半句话中间断开；单个小句超宽才硬断。
    """
    font = fv.load_font("sans", size_px)
    clauses: List[str] = []
    for para in text.replace("\r", "").split("\n"):
        para = para.strip()
        if not para:
            continue
        buf = ""
        for ch in para:
            buf += ch
            if ch in "，。！？；：、,.!?;:":
                clauses.append(buf)
                buf = ""
        if buf:
            clauses.append(buf)
    lines: List[str] = []
    cur = ""
    for cl in clauses:
        cand = cur + cl
        if cur and font.getlength(cand) > max_width_px:
            lines.append(cur)
            cur = cl
        else:
            cur = cand
        # 单个小句本身就超宽：硬断
        while font.getlength(cur) > max_width_px:
            cut = len(cur)
            while cut > 1 and font.getlength(cur[:cut]) > max_width_px:
                cut -= 1
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        lines.append(cur)
    return [ln for ln in lines if ln.strip()]


def snap_to_silence(audio: str, targets: List[float], window: float = 0.7) -> List[float]:
    """把切行边界吸到解说音频里的静音点上。

    先按字数比例算出边界该在哪，再在 ±window 秒内找最安静的一帧：
    切在静音上，观感上就是「一句话说完换下一句」，不会切在字中间。
    """
    if not targets:
        return []
    try:
        import numpy as np
    except ImportError:
        return list(targets)
    wav = audio + ".16k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", audio, "-ac", "1",
                    "-ar", "16000", wav], check=True)
    import wave
    with wave.open(wav, "rb") as w:
        n, sr = w.getnframes(), w.getframerate()
        raw = w.readframes(n)
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    hop = int(sr * 0.02)
    frames = len(pcm) // hop
    if frames < 4:
        os.remove(wav)
        return list(targets)
    rms = np.array([np.sqrt((pcm[i * hop:(i + 1) * hop] ** 2).mean() + 1e-12)
                     for i in range(frames)])
    db = 20 * np.log10(rms)
    out = []
    for t in targets:
        lo = max(0, int((t - window) / 0.02))
        hi = min(frames, int((t + window) / 0.02) + 1)
        if hi <= lo:
            out.append(t)
            continue
        out.append(round((lo + int(np.argmin(db[lo:hi]))) * 0.02, 3))
    os.remove(wav)
    return out


def write_ass(path: str, lines: List[str], times: List[Tuple[float, float]],
              style: dict) -> None:
    """写一份 ASS：我的解说的黄字。

    PlayRes 就是主体区像素，字号直接写像素，不用换算。
    PrimaryColour 是 ASS 的 &HAABBGGRR：#F8D800 → &H00D8F8F8。
    MarginV 把黄字放在主体原字幕的那一条上（见方案的 margin_v_pct）。
    """
    def col(hexv: str) -> str:
        h = hexv.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"&H00{b:02X}{g:02X}{r:02X}"

    ml = int(style["margin_l_px"])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {style['play_res_x']}
PlayResY: {style['play_res_y']}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narration,{style['font']},{style['fontsize_px']},{col(style['color'])},{col(style['color'])},{col(style['stroke_color'])},&H00000000,0,0,0,0,100,100,0,0,{style.get('border_style', 1)},{style['stroke_px']},0,2,{ml},{ml},{style['margin_v_px']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header)
        for (a, b), text in zip(times, lines):
            f.write(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Narration,,0,0,0,,{text}\n")


def sub_style(sub_cfg: dict, sw: int, sh: int) -> dict:
    """方案的字号/边距都是「占主体区高度的百分比」，这里换算成像素。"""
    band = sub_cfg.get("band") or {}
    return {
        "play_res_x": sw, "play_res_y": sh,
        "font": sub_cfg.get("font", "抖音美好体"),
        "fontsize_px": max(8, round(float(sub_cfg.get("fontsize_pct", 6.42)) / 100.0 * sh)),
        "color": sub_cfg.get("color", "#F8D800"),
        "stroke_color": sub_cfg.get("stroke_color", "#000000"),
        "stroke_px": max(0, round(float(sub_cfg.get("stroke_pct", 0.49)) / 100.0 * sh)),
        "margin_v_px": round(float(sub_cfg.get("margin_v_pct", 9.14)) / 100.0 * sh),
        "margin_l_px": round(float(sub_cfg.get("margin_l_pct", 3.7)) / 100.0 * sw),
        "border_style": int(sub_cfg.get("border_style", 1)),
        "band_h": max(1, round(float(band.get("height_pct", 11.0)) / 100.0 * sh)),
        "band_bottom": round(float(band.get("bottom_pct", 7.5)) / 100.0 * sh),
        "band_opacity": float(band.get("opacity", 0.85)),
    }


def make_cover_mask(path: str, width: int, y0: int, y1: int, feather: int,
                    sh: int) -> Tuple[int, int]:
    """生成「模糊遮罩」：字幕那一块全模糊，上下各留 feather 像素渐变过渡。

    盖住主体原字幕**不是压一条黑杠**，而是把原字幕那块**模糊掉**——
    画面其余部分保持清晰，只在字幕所在的一条上糊开，字幕化成一片影子，
    黄字正好落在同一条上。

    返回 (裁切区起点, 裁切区高度)，配合 ffmpeg 里的
    split → boxblur → crop → alphamerge → overlay 使用。
    """
    cy0 = max(0, y0 - feather)
    cy1 = min(sh, y1 + feather)
    h = max(1, cy1 - cy0)
    img = Image.new("L", (width, h), 0)
    d = ImageDraw.Draw(img)
    top = max(0, y0 - cy0)          # 字幕行在遮罩里的上边
    bot = max(top + 1, y1 - cy0)    # 下边
    for i in range(top):            # 上渐变
        d.line([(0, i), (width, i)], fill=int(255 * (i + 1) / max(1, top)))
    for i in range(h - bot):        # 下渐变
        d.line([(0, bot + i), (width, bot + i)],
               fill=int(255 * (1 - i / max(1, h - bot))))
    d.rectangle([0, top, width - 1, min(h - 1, bot - 1)], fill=255)
    img.save(path)
    return cy0, h


# ---------------------------------------------------------------- 时间轴

def build_timeline(plan: dict, scheme: dict, narration_dir: Optional[str]) -> Tuple[list, dict]:
    """算出每一段解说的时长与形态，返回 (blocks, meta)。"""
    ncfg = (scheme.get("narration") or {})
    photo = ncfg.get("photo") or {}
    lead = float(photo.get("lead_in", 0.14))
    tail = float(photo.get("tail", 0.35))

    blocks = []
    for it in plan.get("narration") or []:
        kind = (it.get("kind") or "freeze").lower()
        nid = int(it.get("id", 0))
        audio = it.get("audio")
        if not audio:
            # 默认按 tts_narration.py 的命名找：<解说目录>/解说NN.wav
            audio = f"解说{nid:02d}.wav"
        if not os.path.isabs(audio):
            cand = os.path.join(narration_dir or "", audio)
            audio = cand if os.path.exists(cand) else audio
        if not audio or not os.path.exists(audio):
            raise SystemExit(f"解说 {nid} 找不到音频：{audio}")
        voice = probe(audio)["duration"]
        b = {
            "id": int(it.get("id", 0)),
            "at": float(it["at"]),
            "kind": kind,
            "text": (it.get("text") or "").strip(),
            "audio": os.path.abspath(audio),
            "insert": it.get("insert"),
            "voice_dur": voice,
        }
        if kind in REPLACE_KINDS:
            b["lead"] = lead
            b["dur"] = lead + voice + tail
        else:                       # overlay：画面照常播，只叠解说
            b["lead"] = 0.0
            b["dur"] = voice + tail
        blocks.append(b)
    blocks.sort(key=lambda x: x["at"])

    # 校验：replace 块不能互相咬住，也不能超出成片
    total = float(plan["duration"])
    prev_end = 0.0
    for b in blocks:
        if b["kind"] in REPLACE_KINDS:
            if b["at"] < prev_end - 1e-6:
                raise SystemExit(f"解说 {b['id']} 与前一段咬住了：{b['at']} < {prev_end}")
            if b["at"] + b["dur"] > total + 1e-6:
                raise SystemExit(f"解说 {b['id']} 超出了成片时长：{b['at'] + b['dur']} > {total}")
            prev_end = b["at"] + b["dur"]
    return blocks, {"total": total, "lead": lead, "tail": tail}


# ---------------------------------------------------------------- 解说层

def render_middle(plan: dict, scheme: dict, blocks: list, out_path: str,
                  work: str, cues: Optional[list]) -> dict:
    """做「解说层」中间片：主体分段 + 解说块拼接 + 黄字字幕。"""
    ncfg = (scheme.get("narration") or {})
    sub_cfg = ncfg.get("subtitle") or {}
    photo_cfg = ncfg.get("photo") or {}
    overlay_cfg = ncfg.get("overlay") or {}

    canvas = dict(scheme.get("canvas") or {})
    canvas.update(plan.get("canvas") or {})      # plan 可以改画布（源片分辨率低时用小画布）
    cw = int(canvas.get("width", 1080))
    ch = int(canvas.get("height", 1920))
    fps = int(canvas.get("fps", 25))
    total = float(plan["duration"])
    src = plan["source"]
    base = float(plan.get("start", 0))

    subj = scheme.get("subject") or {}
    aspect = subj.get("aspect", "auto")
    info = probe(src)
    a = fv.resolve_aspect(aspect, info["width"], info["height"])
    geo = fv.compute_geometry(cw, ch, a, 0.5)
    sw = cw                    # 主体区永远满宽
    sh = geo["subject_h"]       # 主体区高度

    replace = [b for b in blocks if b["kind"] in REPLACE_KINDS]
    overlays = [b for b in blocks if b["kind"] not in REPLACE_KINDS]

    st = sub_style(sub_cfg, sw, sh)

    # ---- 主体分段（成片时间轴 == 源片相对时间轴，replace 块占掉自己的时间）
    # 时间线按顺序记：("sub", 起点, 终点) / ("nb", 解说块)
    timeline: List[tuple] = []
    bounds: List[Tuple[float, float]] = []
    cur = 0.0
    for b in replace:
        if b["at"] > cur + 1e-6:
            bounds.append((cur, b["at"]))
            timeline.append(("sub", len(bounds) - 1))
        timeline.append(("nb", b["id"]))
        cur = b["at"] + b["dur"]
    if cur < total - 1e-6:
        bounds.append((cur, total))
        timeline.append(("sub", len(bounds) - 1))

    os.makedirs(work, exist_ok=True)
    cmd: List[str] = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    cmd += ["-ss", f"{base}", "-t", f"{total}", "-i", src]
    idx = 1
    inputs: Dict[str, int] = {}

    # ---- 每段解说要盖住的字幕带（按这一段实际出现字幕的位置来定）
    plan_bands = {int(b.get("id")): b for b in (plan.get("narration") or [])}
    for b in blocks:
        rows = None
        if b["kind"] == "freeze":
            rows = detect_subtitle_rows(src, base + b["at"], sw, sh, work)
        elif b["kind"] == "overlay":
            # 画面一直在动，这一段里字幕可能换行、位置也可能微动：
            # 多取几帧，把出现过的行区间并起来当底条。
            spans = []
            for k in range(5):
                t = base + b["at"] + b["dur"] * (k + 0.5) / 5.0
                r = detect_subtitle_rows(src, t, sw, sh, work)
                if r:
                    spans.append(r)
            if spans:
                rows = (min(r[0] for r in spans), max(r[1] for r in spans))
        ink_h = max(8, round(st["fontsize_px"] * 0.80))
        if rows:
            pad = max(3, round(ink_h * 0.16))
            y0 = max(0, rows[0] - pad)
            y1 = min(sh, rows[1] + pad)
            if y1 - y0 < ink_h:                       # 装不下黄字就把带子撑高
                y0 = max(0, int((rows[0] + rows[1]) / 2 - ink_h / 2))
                y1 = min(sh, y0 + ink_h)
            ink_bottom = y1
        else:
            ink_bottom = sh - st["margin_v_px"] - 8
            y0 = max(0, ink_bottom - ink_h)
            y1 = ink_bottom
        b["cover_y0"] = y0
        b["cover_y1"] = y1
        b["margin_v_px"] = max(0, sh - ink_bottom - 8)
        b["sub_style"] = dict(st)
        b["sub_style"]["margin_v_px"] = b["margin_v_px"]
        # photo 换的是一张图，本来就没有主体原字幕，不用遮
        b["use_cover"] = b["kind"] in ("freeze", "overlay")

    # replace 块的素材与解说音频
    for b in replace:
        if b["kind"] in ("freeze", "photo"):
            still = b.get("insert")
            if b["kind"] == "freeze":
                still = os.path.join(work, f"定格-{b['id']}.png")
                grab_still(src, base + b["at"], still, sw, sh, subj)
            cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{b['dur']}", "-i", still]
            inputs[f"media{b['id']}"] = idx
            idx += 1
        else:                                   # video
            cmd += ["-i", b["insert"]]
            inputs[f"media{b['id']}"] = idx
            idx += 1
        cmd += ["-i", b["audio"]]
        inputs[f"voice{b['id']}"] = idx
        idx += 1

    # overlay 块的解说音频与字幕底条
    for b in overlays:
        cmd += ["-i", b["audio"]]
        inputs[f"voice{b['id']}"] = idx
        idx += 1

    # 模糊遮罩（每段一块）：把主体原字幕那一块糊掉
    cover_cfg = ncfg.get("cover") or {}
    for b in blocks:
        if not b.get("use_cover"):
            continue
        mask = os.path.join(work, f"模糊遮罩-{b['id']}.png")
        cy0, cover_h = make_cover_mask(mask, sw, b["cover_y0"], b["cover_y1"],
                                       int(cover_cfg.get("feather_px", 24)), sh)
        b["cover_crop_y"] = cy0
        b["cover_crop_h"] = cover_h
        cmd += ["-loop", "1", "-framerate", str(fps), "-i", mask]
        inputs[f"mask{b['id']}"] = idx
        idx += 1

    # 快门音效：每段解说各挂一个输入（同一个输入不能被两处滤镜同时消费）
    sfx = (ncfg.get("photo") or {}).get("sfx")
    sfx_path = sfx if sfx and os.path.isabs(sfx) else os.path.join(MODE_DIR, sfx or "")
    sfx_ok = bool(sfx_path and os.path.exists(sfx_path))
    for b in replace:
        if not sfx_ok:
            inputs[f"sfx{b['id']}"] = None
            continue
        cmd += ["-i", sfx_path]
        inputs[f"sfx{b['id']}"] = idx
        idx += 1

    fc: List[str] = []

    # ---- 主体画面分段
    n_bound = len(bounds)
    if n_bound:
        delogo = subj.get("delogo")
        head = "[0:v]"
        if delogo:
            boxes = delogo if isinstance(delogo, list) else [delogo]
            dl = ",".join(f"delogo={b}" for b in boxes if b)
            if dl:
                head += dl + ","
        fc.append(f"{head}split={n_bound}" + "".join(f"[sv{i}]" for i in range(n_bound)))
        sharpen = subj.get("sharpen") or {}
        sharp = ""
        if sharpen:
            sharp = (f",unsharp={sharpen.get('luma_msize_x', 5)}:{sharpen.get('luma_msize_y', 5)}"
                     f":{sharpen.get('luma_amount', 0.6)}"
                     f":{sharpen.get('luma_msize_x', 5)}:{sharpen.get('luma_msize_y', 5)}:0")
        for i, (s0, s1) in enumerate(bounds):
            dur = s1 - s0
            chain = (f"[sv{i}]trim=start={s0:.3f}:end={s1:.3f},setpts=PTS-STARTPTS,fps={fps},"
                     f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
                     f"setsar=1{sharp},format=yuv420p,"
                     f"tpad=stop_mode=clone:stop_duration=1,trim=duration={dur:.3f},"
                     f"setpts=PTS-STARTPTS")
            if cues:
                srt = write_segment_srt(cues, s0, s1, os.path.join(work, f"台词-{i}.srt"))
                if srt:
                    chain += f",subtitles='{esc_filter_path(srt)}'"
                    chain = chain.replace(",format=yuv420p,", "")
                    chain += ",format=yuv420p"
            fc.append(chain + f"[seg{i}v]")

        fc.append(f"[0:a]asplit={n_bound}" + "".join(f"[sa{i}]" for i in range(n_bound)))
        duck = float(overlay_cfg.get("duck", 0.16))
        for i, (s0, s1) in enumerate(bounds):
            dur = s1 - s0
            expr = duck_expr(overlays, s0, s1, duck)
            chain = (f"[sa{i}]atrim=start={s0:.3f}:end={s1:.3f},asetpts=PTS-STARTPTS,"
                     f"aresample=44100,aformat=sample_fmts=fltp:sample_rates=44100:"
                     f"channel_layouts=stereo")
            if expr:
                chain += f",volume={expr}"
            chain += (f",apad=whole_dur={dur:.3f},atrim=end={dur:.3f},"
                      f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo")
            fc.append(chain + f"[seg{i}a]")

    # ---- replace 块（定住 / 照片 / 别的视频）
    for b in replace:
        dur = b["dur"]
        mi = inputs[f"media{b['id']}"]
        if b["kind"] in ("freeze", "photo"):
            zoom = float((photo_cfg.get("zoom_pct") or {}).get(b["kind"], 0.0)) / 100.0
            in_label = f"[{mi}:v]"
            filters = (f"scale={sw}:{sh}:force_original_aspect_ratio=increase,"
                       f"crop={sw}:{sh},setsar=1")
            if zoom > 0:                      # 只给 photo 用；freeze 就定住不动
                filters += (f",scale=w='iw*(1+{zoom:.4f}*t/{dur:.3f})':"
                            f"h='ih*(1+{zoom:.4f}*t/{dur:.3f})':eval=frame")
                filters += f",crop={sw}:{sh}"
            filters += f",fps={fps},format=yuv420p"
        else:
            in_label = f"[{mi}:v]"
            filters = (f"trim=0:{dur:.3f},setpts=PTS-STARTPTS,fps={fps},"
                       f"scale={sw}:{sh}:force_original_aspect_ratio=increase,crop={sw}:{sh},"
                       f"setsar=1,format=yuv420p")
        flash = float(photo_cfg.get("flash_seconds", 0.12))
        if flash > 0:
            filters += f",fade=t=in:st=0:d={flash:.3f}:color=white"
        # 遮盖主体原字幕：把字幕那一块模糊掉（不是压黑条）
        if b.get("use_cover"):
            label = blur_cover_chain(in_label, filters, b, inputs[f"mask{b['id']}"],
                                     sw, cover_cfg, fc, f"b{b['id']}")
        else:
            fc.append(f"{in_label}{filters}[pre{b['id']}]")
            label = f"[pre{b['id']}]"
        # 黄字字幕（相对本块计时）+ 收尾
        post = ""
        lines, times = narration_lines(b, b["sub_style"], work)
        if lines:
            ass = os.path.join(work, f"解说字幕-{b['id']}.ass")
            write_ass(ass, lines, times, b["sub_style"])
            post += f"subtitles='{esc_filter_path(ass)}',"
        post += (f"tpad=stop_mode=clone:stop_duration=1,trim=duration={dur:.3f},"
                 f"setpts=PTS-STARTPTS")
        fc.append(f"{label}{post}[nb{b['id']}v]")

        # 解说音频（快门在前，开口在后）
        vi = inputs[f"voice{b['id']}"]
        gain = float((ncfg.get("voice") or {}).get("gain_db", 6.0))
        chain = (f"[{vi}:a]aresample=44100,aformat=sample_fmts=fltp:sample_rates=44100:"
                 f"channel_layouts=stereo")
        if abs(gain) > 0.01:
            chain += f",volume={10 ** (gain / 20.0):.4f}"
        if b["lead"] > 0:
            chain += f",adelay={int(round(b['lead'] * 1000))}:all=1"
        chain += f"[nar{b['id']}]"
        fc.append(chain)
        sfx_idx = inputs.get(f"sfx{b['id']}")
        if sfx_idx is not None:
            sv = float(photo_cfg.get("sfx_volume", 1.8))
            fc.append(f"[{sfx_idx}:a]atrim=0:0.42,aresample=44100,"
                      f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
                      f"volume={sv}[sfxb{b['id']}]")
            fc.append(f"[nar{b['id']}][sfxb{b['id']}]"
                      f"amix=inputs=2:normalize=0:duration=first[mix{b['id']}]")
        else:
            fc.append(f"[nar{b['id']}]anull[mix{b['id']}]")
        fc.append(f"[mix{b['id']}]apad=whole_dur={dur:.3f},atrim=end={dur:.3f},"
                  f"aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[nb{b['id']}a]")

    # ---- 拼接（按时间线顺序）
    seg_labels: List[str] = []
    for kind, key in timeline:
        if kind == "sub":
            seg_labels += [f"[seg{key}v]", f"[seg{key}a]"]
        else:
            seg_labels += [f"[nb{key}v]", f"[nb{key}a]"]
    fc.append("".join(seg_labels) + f"concat=n={len(seg_labels) // 2}:v=1:a=1[midv][mida]")

    # ---- overlay 块：解说叠在连续画面上
    cur_v, cur_a = "[midv]", "[mida]"
    ov_ass_events = []
    for b in overlays:
        vi = inputs[f"voice{b['id']}"]
        delay = int(round((b["at"] + b["lead"]) * 1000))
        gain = float((ncfg.get("voice") or {}).get("gain_db", 6.0))
        vol = f",volume={10 ** (gain / 20.0):.4f}" if abs(gain) > 0.01 else ""
        fc.append(f"[{vi}:a]aresample=44100,aformat=sample_fmts=fltp:sample_rates=44100:"
                  f"channel_layouts=stereo{vol},adelay={delay}:all=1[ov{b['id']}a]")
        fc.append(f"{cur_a}[ov{b['id']}a]amix=inputs=2:normalize=0:duration=first[mixov{b['id']}]")
        cur_a = f"[mixov{b['id']}]"
        cur_v = blur_cover_chain(cur_v, "", b, inputs[f"mask{b['id']}"], sw,
                                 cover_cfg, fc, f"o{b['id']}",
                                 enable=f"between(t,{b['at']:.3f},{b['at'] + b['dur']:.3f})")
        lines, times = narration_lines(b, b["sub_style"], work)
        if lines:
            ov_ass_events.append((lines, [(b["at"] + x, b["at"] + y2) for (x, y2) in times],
                                  b["sub_style"]))

    if ov_ass_events:
        ass = os.path.join(work, "解说字幕-overlay.ass")
        write_ass_multi(ass, ov_ass_events, st)
        fc.append(f"{cur_v}subtitles='{esc_filter_path(ass)}'[midv2]")
        cur_v = "[midv2]"

    fc.append(f"{cur_v}format=yuv420p[midout]")
    fc.append(f"{cur_a}aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[midouta]")

    cmd += ["-filter_complex", ";".join(fc), "-map", "[midout]", "-map", "[midouta]"]
    cmd += ["-t", f"{total}", "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", out_path]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        with open(os.path.join(work, "ffmpeg-错误.log"), "w", encoding="utf-8") as f:
            f.write(" ".join(cmd) + "\n\n" + res.stderr)
        print(res.stderr[-1500:], file=sys.stderr)
        raise SystemExit("ffmpeg 合成「解说层」失败（完整命令见 work/ffmpeg-错误.log）")
    return {"subject_w": sw, "subject_h": sh, "fps": fps, "total": total,
            "canvas": [cw, ch],
            "bounds": bounds, "replace": replace, "overlays": overlays}


def blur_cover_chain(src_label: str, filters: str, b: dict, mask_idx: int, sw: int,
                     cover_cfg: dict, fc: list, tag: str,
                     enable: Optional[str] = None) -> str:
    """把主体原字幕那一块**模糊掉**（不是压一条黑杠）。

    split → boxblur → crop（只取字幕那一条）→ alphamerge（把遮罩当 alpha）
    → overlay 回原位。画面其余部分一点不动，只有字幕化成一片影子。
    """
    r = int(cover_cfg.get("blur_radius_px", 10))
    cy, cov_h = b["cover_crop_y"], b["cover_crop_h"]
    if filters:
        fc.append(f"{src_label}{filters}[pre{tag}]")
        pre = f"[pre{tag}]"
    else:
        pre = src_label
    fc.append(f"{pre}split=2[cmain{tag}][csrc{tag}]")
    fc.append(f"[csrc{tag}]boxblur=luma_radius={r}:luma_power=2[cb{tag}]")
    fc.append(f"[cb{tag}]crop={sw}:{cov_h}:0:{cy},format=rgba[cba{tag}]")
    fc.append(f"[{mask_idx}:v]format=gray[cmg{tag}]")
    fc.append(f"[cba{tag}][cmg{tag}]alphamerge[cbm{tag}]")
    en = f":enable='{enable}'" if enable else ""
    fc.append(f"[cmain{tag}][cbm{tag}]overlay=0:{cy}:format=auto{en}[cov{tag}]")
    return f"[cov{tag}]"


def duck_expr(overlays: list, s0: float, s1: float, duck: float) -> str:
    """主体原声在 overlay 段落里压低的音量表达式（段内局部时间）。"""
    wins = []
    for b in overlays:
        a = max(b["at"], s0)
        bnd = min(b["at"] + b["dur"], s1)
        if bnd - a > 0.05:
            wins.append((a - s0, bnd - s0))
    if not wins:
        return ""
    terms = "+".join(f"between(t\\,{a:.3f}\\,{b:.3f})" for a, b in wins)
    return f"'if(gt({terms}\\,0)\\,{duck}\\,1)':eval=frame"


def detect_subtitle_rows(src: str, t: float, sw: int, sh: int,
                         work: str) -> Optional[Tuple[int, int]]:
    """找出主体原字幕在**主体区**里的行区间（返回 y0..y1）。

    剧集的字幕位置会随场景变，所以不能写死高度：每次都按这一段实际出现的位置
    来放黄字，才谈得上「盖住原字幕」。

    判据用**横向边缘密度**而不是亮度：字幕每个字都带一圈黑描边，一行里因此有
    大量强横向梯度；而白衣服、亮盔甲只是整体明亮，没有这种密集边缘。
    在**源片原始分辨率**上判断最准（放大后描边被抹平了），再换算到主体区坐标。
    """
    try:
        import numpy as np
    except ImportError:
        return None
    raw = os.path.join(work, "字幕探测.png")
    try:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", src,
                        "-frames:v", "1", raw], check=True)
        a = np.asarray(Image.open(raw).convert("L")).astype(int)
    except Exception:
        return None
    finally:
        if os.path.exists(raw):
            os.remove(raw)
    H, W = a.shape
    if H < 20:
        return None
    grad = np.abs(np.diff(a, axis=1))
    edges = (grad > 55).sum(axis=1)
    need = max(25, int(W * 0.16))
    lo = int(H * 0.55)
    rows = [y for y in range(lo, H) if edges[y] >= need]
    if not rows:
        return None
    groups: List[Tuple[int, int]] = []
    start = prev = rows[0]
    for y in rows[1:]:
        if y - prev > 2:
            groups.append((start, prev))
            start = y
        prev = y
    groups.append((start, prev))
    # 字幕是一行行字（至少 4 行），且不超过画面高 10%
    groups = [g for g in groups if 4 <= g[1] - g[0] <= H * 0.10]
    if not groups:
        return None
    g = max(groups, key=lambda x: x[1])
    return (round(g[0] / H * sh), round(g[1] / H * sh))


def grab_still(src: str, t: float, out_png: str, w: int, h: int, subj: dict) -> None:
    """抽一帧做定住画面（带台标擦除，坐标按源片原始像素）。"""
    vf = []
    delogo = subj.get("delogo")
    if delogo:
        boxes = delogo if isinstance(delogo, list) else [delogo]
        vf.append(",".join(f"delogo={b}" for b in boxes if b))
    vf.append(f"scale={w}:{h}:force_original_aspect_ratio=increase")
    vf.append(f"crop={w}:{h}")
    vf.append("setsar=1")
    sharp = subj.get("sharpen") or {}
    if sharp:
        vf.append(f"unsharp={sharp.get('luma_msize_x', 5)}:{sharp.get('luma_msize_y', 5)}:"
                  f"{sharp.get('luma_amount', 0.6)}:{sharp.get('luma_msize_x', 5)}:"
                  f"{sharp.get('luma_msize_y', 5)}:0")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", src,
                    "-frames:v", "1", "-vf", ",".join(vf), out_png], check=True)


def write_segment_srt(cues: list, s0: float, s1: float, path: str) -> Optional[str]:
    """把主体自己的台词字幕切成这一段（时间相对本段起点）。"""
    rows = []
    for c in cues:
        a, b = float(c["a"]), float(c["b"])
        if b <= s0 or a >= s1:
            continue
        rows.append((max(a, s0) - s0, min(b, s1) - s0, (c.get("t") or "").strip()))
    if not rows:
        return None
    with open(path, "w", encoding="utf-8") as f:
        for i, (a, b, t) in enumerate(rows, 1):
            f.write(f"{i}\n{ass_time(a).replace('.', ',')} --> {ass_time(b).replace('.', ',')}\n{t}\n\n")
    return path


def narration_lines(b: dict, st: dict, work: str) -> Tuple[List[str], List[Tuple[float, float]]]:
    """解说词 → 显示行 + 每行的时间区间（相对本块起点）。"""
    size = st["fontsize_px"]
    max_w = st["play_res_x"] - 2 * st["margin_l_px"]
    lines = wrap_narration(b["text"], size, max_w)
    if not lines:
        return [], []
    # 目标切点：按字数比例
    total_chars = sum(len(l) for l in lines) or 1
    acc = 0
    targets = []
    for ln in lines[:-1]:
        acc += len(ln)
        targets.append(acc / total_chars * b["voice_dur"])
    snapped = snap_to_silence(b["audio"], targets)
    # 每行的区间
    times: List[Tuple[float, float]] = []
    prev = 0.0
    for i, ln in enumerate(lines):
        end = snapped[i] if i < len(snapped) else b["voice_dur"]
        end = max(end, prev + 0.35)
        times.append((prev, end))
        prev = end
    times[-1] = (times[-1][0], max(b["voice_dur"], times[-1][1]))
    # 本块内的时间 + 开口前的静默
    lead = b["lead"]
    times = [(lead + a, lead + b) for a, b in times]
    return lines, times


def write_ass_multi(path: str, groups: list, style: dict) -> None:
    """写一份含多组事件的 ASS（overlay 用绝对时间）。

    groups = [(行, 时间区间, 样式), ...]；样式不同时每组各用各的。
    """
    def col(hexv: str) -> str:
        h = hexv.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"&H00{b:02X}{g:02X}{r:02X}"

    style = groups[0][2] if groups and len(groups[0]) > 2 else style
    ml = int(style["margin_l_px"])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {style['play_res_x']}
PlayResY: {style['play_res_y']}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Narration,{style['font']},{style['fontsize_px']},{col(style['color'])},{col(style['color'])},{col(style['stroke_color'])},&H00000000,0,0,0,0,100,100,0,0,{style.get('border_style', 1)},{style['stroke_px']},0,2,{ml},{ml},{style['margin_v_px']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header)
        for grp in groups:
            lines, times = grp[0], grp[1]
            for (a, b), text in zip(times, lines):
                f.write(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Narration,,0,0,0,,{text}\n")


# ---------------------------------------------------------------- 套上下区

def wrap_bands(plan: dict, scheme: dict, middle: str, out_path: str, work: str,
               bgm: Optional[str], meta: dict) -> None:
    """把解说层套进方案一的上下区（复用 render_framed_video 的合成器）。"""
    from PIL import Image
    cw, ch = meta["canvas"]
    fps = meta["fps"]
    total = meta["total"]

    layout = fv.get_layout(scheme["layout"])
    text_spec = {"text": {
        "title": plan.get("title", ""),
        "subtitle": plan.get("subtitle", ""),
        "note": "", "credit": "",
    }}
    blocks = rv.active_blocks(layout, text_spec)
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    for band_name in ("top", "bottom"):
        stack_cfg = (layout.get("band_stack") or {}).get(band_name, {})
        rv.render_band(layer, blocks, text_spec, meta["geo"], band_name, stack_cfg)

    text_rule = scheme.get("text") or {}
    rows = text_rule.get("bottom_rows")
    contents = {"tags": " ".join(t.lstrip("#") for t in plan.get("tags", [])),
                "source": plan.get("source_line", ""),
                "detail": plan.get("detail", "")}
    if rows:
        draw_bottom_rows(layer, meta["geo"], blocks, rows, contents, cw, ch,
                         valign=text_rule.get("bottom_valign", "bottom"))
    text_png = os.path.join(work, "文字层.png")
    layer.save(text_png)

    band = dict(layout.get("band") or {})
    band_png = None
    if band.get("style", "solid") != "blur":
        band_png = os.path.join(work, "底图.png")
        fv.render_band_background(band, cw, ch, meta["geo"]).save(band_png)

    ncfg = scheme.get("narration") or {}
    duck_cfg = ncfg.get("bgm_duck") or {}
    # plan 可以覆盖 BGM 音量：源片原声很响时（自带语音水印），方案里的 0.045 会
    # 垫底到听不见，要按这一支的实际响度调。
    plan_bgm = plan.get("bgm") or {}
    bgm_vol = float(plan_bgm.get("volume",
                                  (scheme.get("bgm") or {}).get("volume", 0.045)))
    bgm_spec = {"path": bgm, "volume": bgm_vol}
    if bgm and duck_cfg:
        bgm_spec["duck"] = build_duck(meta, bgm_vol,
                                      bgm_vol * float(duck_cfg.get("during_ratio", 0.31)))

    spec = {
        "work": scheme.get("id", "scheme"),
        "layout": scheme["layout"],
        "canvas": {"ratio": "9:16", "width": cw, "height": ch, "fps": fps},
        "duration": total,
        "subject": {"path": middle, "aspect": (scheme.get("subject") or {}).get("aspect", "auto"),
                    "fit": (scheme.get("subject") or {}).get("fit", "cover"),
                    "start": 0, "keep_audio": True, "audio_volume": 1.0},
        "text": text_spec["text"],
        "bgm": bgm_spec,
        "fade": scheme.get("fade", {"video_in": 1.0, "video_out": 1.0,
                                     "audio_in": 1.0, "audio_out": 1.0}),
        "text_fade": scheme.get("text_fade", {"start": 0.0, "duration": 1.0}),
        "output": out_path,
    }
    cmd = rv.build_command(spec, meta["geo"], cw, ch, fps, total, middle, True,
                            band_png, text_png, out_path)
    # 主体原声（此时是解说层）也要跟着首尾淡
    fade = scheme.get("fade") or {}
    ain, aout = float(fade.get("audio_in", 0)), float(fade.get("audio_out", 0))
    if ain > 0 or aout > 0:
        af = []
        if ain > 0:
            af.append(f"afade=t=in:st=0:d={ain}")
        if aout > 0:
            af.append(f"afade=t=out:st={max(0.0, total - aout):.3f}:d={aout}")
        cmd = [c.replace("[0:a]aresample=44100,volume=",
                         "[0:a]aresample=44100," + ",".join(af) + ",volume=")
                if "filter_complex" in c else c for c in cmd]
    # 提速（只改算法不改观感）：上下区的模糊底用 gblur，在全画布上极慢，
    # 先降到 1/4 尺寸模糊再放大。
    qw, qh = cw // 4, ch // 4
    sigma = max(1.0, float((scheme.get("band") or {}).get("blur_sigma_pct", 3.0)) / 100.0 * ch)
    cmd = [c.replace(f"scale={cw}:{ch}:force_original_aspect_ratio=increase,"
                     f"crop={cw}:{ch},gblur=sigma={sigma:.2f}",
                     f"scale={qw}:{qh}:force_original_aspect_ratio=increase,"
                     f"crop={qw}:{qh},gblur=sigma={sigma / 4:.2f},scale={cw}:{ch}")
            if "filter_complex" in c else c for c in cmd]
    if "-preset" in cmd:
        cmd[cmd.index("-preset") + 1] = "veryfast"
    if "-crf" in cmd:
        cmd[cmd.index("-crf") + 1] = "20"
    cmd += ["-threads", "4"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr[-4000:], file=sys.stderr)
        raise SystemExit("ffmpeg 套上下区失败")
    for p in (text_png, band_png):
        if p and os.path.exists(p):
            os.remove(p)


def build_duck(meta: dict, base: float, during: float) -> list:
    """BGM 在解说段落里压低的区间（成片时间轴）。"""
    wins = []
    for b in meta["replace"]:
        wins.append((b["at"], b["at"] + b["dur"]))
    for b in meta["overlays"]:
        wins.append((b["at"], b["at"] + b["dur"]))
    wins.sort()
    return [{"from": a, "to": b, "volume": during} for a, b in wins]


def draw_bottom_rows(layer, geo, blocks, rows, contents, cw, ch, valign="bottom"):
    """下区若干行（与方案一的 render_scheme 保持一致）。"""
    style = next((b for b in blocks if b["role"] == "credit"), None)
    if style is None:
        return
    by0 = geo["subject_y"] + geo["subject_h"]
    by1 = geo["canvas"][1]
    line_gap = round(style.get("line_gap_pct", 0.8) / 100.0 * ch)
    prepared = []
    for row in rows:
        items = []
        for key, place in row.items():
            txt = contents.get(key, "")
            if not txt:
                continue
            blk = dict(style)
            blk["max_width_pct"] = place.get("width_pct", 88)
            lines = fv.block_lines(blk, txt, cw, ch)
            if not lines:
                continue
            h = sum(l["ink"][3] - l["ink"][1] for l in lines) + line_gap * (len(lines) - 1)
            items.append({"lines": lines, "h": h, "align": place.get("align", "left"),
                          "x_pct": place.get("x_pct", 6)})
        if items:
            prepared.append(items)
    if not prepared:
        return
    total = sum(max(it["h"] for it in r) for r in prepared) + line_gap * (len(prepared) - 1)
    if valign == "top":
        pad = round(1.2 / 100.0 * ch)
        y = by0 + pad
    else:
        pad = round(style.get("pad_pct", 1.8) / 100.0 * ch)
        y = by1 - pad - total
    for items in prepared:
        row_h = max(it["h"] for it in items)
        for it in items:
            anchor = round(it["x_pct"] / 100.0 * cw)
            yy = y + (row_h - it["h"])
            for ln in it["lines"]:
                ink = ln["ink"]
                x = rv.place_x(it["align"], anchor, ink)
                fv.composite(layer, ln["sprite"], x, yy - ink[1])
                yy += (ink[3] - ink[1]) + line_gap
        y += row_h + line_gap


def pick_bgm(scheme: dict) -> Optional[str]:
    bgm = scheme.get("bgm") or {}
    d = bgm.get("dir")
    if d and not os.path.isabs(d):
        d = os.path.join(SKILL, d)          # 方案里的路径相对技能根
    if not d or not os.path.isdir(d):
        return None
    need = float(bgm.get("min_seconds", 180))
    best, best_dur = None, 0.0
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith((".mp3", ".m4a", ".wav")):
            continue
        p = os.path.join(d, name)
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "csv=p=0", p], capture_output=True, text=True, timeout=30)
        try:
            dur = float(out.stdout.strip())
        except ValueError:
            continue
        if dur >= need:
            return p
        if dur > best_dur:
            best, best_dur = p, dur
    return best


# ---------------------------------------------------------------- 主流程

def main() -> int:
    ap = argparse.ArgumentParser(description="按 H2 文字解说方案渲染装框视频")
    ap.add_argument("--scheme", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--narration-dir", default=None, help="解说音频目录")
    ap.add_argument("--bgm", default=None)
    ap.add_argument("--cues", default=None, help="主体台词字幕 cue JSON（可选）")
    ap.add_argument("--work", default=WORK)
    ap.add_argument("--keep", action="store_true", help="保留中间片与字幕层")
    ap.add_argument("--dry-run", action="store_true", help="只算时间轴，不合成")
    opts = ap.parse_args()

    scheme = json.load(open(opts.scheme, encoding="utf-8"))
    plan_all = json.load(open(opts.plan, encoding="utf-8"))
    plan = plan_all[0] if isinstance(plan_all, list) else plan_all

    blocks, tmeta = build_timeline(plan, scheme, opts.narration_dir)
    print("=" * 64)
    print(f"{scheme.get('id')} {scheme.get('name')}｜成片 {tmeta['total']:.1f}s｜"
          f"主体 {plan.get('source')} @ {plan.get('start', 0):.1f}s")
    print("=" * 64)
    for b in blocks:
        print(f"  [{b['kind']:7s}] {b['at']:7.1f}s +{b['dur']:5.2f}s  "
              f"（语音 {b['voice_dur']:.2f}s）  {b['text'][:26]}")

    if opts.dry_run:
        return 0

    os.makedirs(opts.outdir, exist_ok=True)
    os.makedirs(opts.work, exist_ok=True)
    cues = None
    if opts.cues and os.path.exists(opts.cues):
        d = json.load(open(opts.cues, encoding="utf-8"))
        cues = d.get(str(plan.get("no", "")), d.get(plan.get("no")))
        if isinstance(cues, dict):
            cues = cues.get("cues")

    middle = os.path.join(opts.work, "解说层.mp4")
    t0 = time.time()
    meta = render_middle(plan, scheme, blocks, middle, opts.work, cues)
    cw, ch = meta["canvas"]
    info = probe(plan["source"])
    meta["geo"] = fv.compute_geometry(
        cw, ch,
        fv.resolve_aspect((scheme.get("subject") or {}).get("aspect", "auto"),
                           info["width"], info["height"]),
        float(fv.get_layout(scheme["layout"]).get("top_ratio", 0.5)))
    print(f"  解说层 {time.time() - t0:.0f}s")

    out_path = os.path.join(opts.outdir, os.path.basename(plan.get("output") or
                                                         f"{scheme.get('id')}-{plan.get('no', 1)}.mp4"))
    bgm = opts.bgm or (plan.get("bgm") or {}).get("path") or pick_bgm(scheme)
    wrap_bands(plan, scheme, middle, out_path, opts.work, bgm, meta)
    if not opts.keep:
        for p in (middle,):
            if os.path.exists(p):
                os.remove(p)
    print(f"✓ {out_path}  {os.path.getsize(out_path) / 1e6:.1f}MB  "
          f"BGM {os.path.basename(bgm) if bgm else '无'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
