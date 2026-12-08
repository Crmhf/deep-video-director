#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染层的纯函数：把 spec 排成文字事件、算每帧该显示什么、拼 ffmpeg 命令。

被 render_stock_video.py 使用，不单独执行。画面分两层：
  背景轨  bg.mp4      —— 先用 ffmpeg 把素材按镜头拼好（切镜 / 叠化 / 静帧缓推）
  叠加层  RGBA 原始帧 —— 封面、Logo、文字由这里逐帧算好，从管道喂给 ffmpeg 叠到背景上
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

from _sf_common import SpecError, basis_px, color_rgb, load_font, wrap_text
from _sf_text import Item, Line, Sprite, compose, fit_sprite, full_frame_sprite, render_block, tinted

State = Tuple[List[Item], float, int]  # (精灵列表, 整体不透明度, 入场动画的帧序号：0 = 不在动画中)

GLITCH_COLORS = ("#2BD9F5", "#FF7A1A")  # T2 入场色散：青色分身往左错位，橙色分身往右


def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def _unit_px(cfg: dict, cw: int, ch: int) -> int:
    """描边、阴影的百分比跟着字号走：字号按短边算，它们也按短边算。"""
    basis = cfg.get("stroke_basis", cfg.get("size_basis", "height"))
    return min(cw, ch) if basis == "min_side" else ch


def _t2_lines(ln: dict, cfg: dict) -> List[Line]:
    kw_col, col = color_rgb(cfg["keyword_color"]), color_rgb(cfg["color"])
    return [[(text, kw_col if is_kw else col) for text, is_kw in line] for line in ln["lines"]]


def build_events(spec: dict, tpl: dict, cw: int, ch: int) -> Tuple[List[dict], List[Item]]:
    """把 spec 里的文字排成精灵。返回（随时间变化的事件, 全程常驻的元素）。"""
    tid = spec["template"]
    statics: List[Item] = []
    events: List[dict] = []

    if tid == "T1":
        for block in tpl["blocks"]:
            text = (spec.get("text") or {}).get(block["role"])
            if not text:
                continue
            lines = [[(ln, color_rgb(block["color"]))] for ln in text.split("\n")]
            spr = render_block(lines, block["font"], basis_px(block["size_pct"], cw, ch), block, ch)
            cx, cy = cw // 2, round(block["y_pct"] / 100 * ch)
            if block.get("anchor") == "first_line":
                # 首行中心对齐：第一行的墨迹中心落在 y_pct，后面的行往下排（参考片就是这样的）
                ax, ay = spr.place_first_line(cx, cy)
            else:
                ax, ay = cx, cy
            statics.append((spr, ax, ay, 1.0))

    elif tid == "T2":
        cfg, pace = tpl["line"], tpl["pace"]
        size = basis_px(cfg["size_pct"], cw, ch, cfg.get("size_basis", "height"))
        unit = _unit_px(cfg, cw, ch)
        ay = round(cfg["y_pct"] / 100 * ch)
        fade_out = float(pace.get("fade_out", 0.1))
        glitch = float(pace.get("glitch_seconds", 0.0)) if pace.get("entrance") == "glitch" else 0.0
        split = round(min(cw, ch) * 0.016)

        def group(ln: dict, eid: int, start: float, end: float, fade: float) -> dict:
            """一组台词：整组直接出现，前几帧带色散；最后 fade 秒淡出，下一组紧接着进来。"""
            spr = render_block(_t2_lines(ln, cfg), cfg["font"], size, cfg, unit)
            ghosts = [(tinted(spr, color_rgb(GLITCH_COLORS[0])), -split, 1),
                      (tinted(spr, color_rgb(GLITCH_COLORS[1])), split, -1)] if glitch else []
            return {"id": eid, "start": start, "end": end, "label": ln["text"],
                    "appear": "glitch" if glitch else "fade", "fade_in": 0.0, "fade_out": fade,
                    "glitch_seconds": glitch, "items": [(spr, cw // 2, ay, 1.0)], "ghosts": ghosts}

        lines = spec.get("lines") or []
        if lines and glitch and pace.get("opening_flash"):
            # 开场：第 0 秒先带故障感地闪一下第一组，空到 lead_in 再正式出现（参考片如此）
            events.append(group(lines[0], 0, 0.0, glitch, 0.0))
        events += [group(ln, ln["id"], ln["start"], ln["end"], fade_out) for ln in lines]
        footer = spec.get("footer")
        if footer:
            fcfg = tpl["footer"]
            basis = cfg.get("size_basis", "height")
            for text, fline in zip(footer["lines"], fcfg["lines"]):
                spr = render_block([[(text, color_rgb(fline["color"]))]], fcfg["font"],
                                   basis_px(fline["size_pct"], cw, ch, basis), fline, min(cw, ch))
                statics.append((spr, cw // 2, round(fline["y_pct"] / 100 * ch), 1.0))

    else:
        cfg = tpl["line"]
        size = basis_px(cfg["size_pct"], cw, ch)
        font = load_font(cfg["font"], size)
        max_w = round(cfg["max_width_pct"] / 100 * cw)
        appear = tpl.get("appear") or {"type": "cut", "fade_in": 0.0, "fade_out": 0.0}
        tail = float(tpl["timing"].get("subtitle_tail", 0.0))
        for ln in spec.get("lines") or []:
            text = ln.get("display") or ln["text"]
            lines = [[(part, color_rgb(cfg["color"]))] for part in wrap_text(text, font, max_w)]
            spr = render_block(lines, cfg["font"], size, cfg, ch)
            events.append({"id": ln["id"], "start": ln["start"], "end": ln["end"] + tail,
                           "label": text, "appear": appear["type"],
                           "fade_in": float(appear.get("fade_in", 0.0)),
                           "fade_out": float(appear.get("fade_out", 0.0)),
                           "glitch_seconds": 0.0,
                           "items": [(spr, cw // 2, round(cfg["y_pct"] / 100 * ch), 1.0)],
                           "ghosts": []})
    return events, statics


def add_overlays(spec: dict, tpl: dict, statics: List[Item], cw: int, ch: int
                 ) -> Tuple[List[Item], Optional[Item], float, float]:
    """Logo 与片头封面。返回 (常驻元素, 封面精灵或 None, 封面秒数, 封面淡出秒数)。"""
    logo = spec.get("logo")
    if logo and logo.get("path"):
        height = round(float(logo.get("height_pct", 12)) / 100 * ch)
        spr = fit_sprite(Image.open(logo["path"]), height, cw, ch)
        w, h = spr.img.size
        right = round(float(logo.get("right_pct", 8)) / 100 * cw)
        top = round(float(logo.get("top_pct", 4)) / 100 * ch)
        statics = statics + [(spr, cw - right - w // 2, top + h // 2, 1.0)]
    cover = spec.get("cover")
    if not (cover and cover.get("path")):
        return statics, None, 0.0, 0.0
    spr = full_frame_sprite(Image.open(cover["path"]), cw, ch)
    tpl_cover = tpl.get("cover") or {}
    return statics, (spr, cw // 2, ch // 2, 1.0), \
        float(cover.get("seconds", tpl_cover.get("seconds", 0.1))), \
        float(cover.get("fade_out", tpl_cover.get("fade_out", 0.0)))


def event_state(ev: dict, t: float) -> Optional[State]:
    """t 时刻这个事件显示什么；不显示返回 None。

    淡入在开头 fade_in 秒内完成，淡出在结尾 fade_out 秒内完成，都不占用别的时间。
    帧序号 > 0 表示正处于入场色散动画中（T2 的前几帧）。
    """
    start, end = ev["start"], ev["end"]
    fin, fout = float(ev["fade_in"]), float(ev["fade_out"])
    if t < start or t >= end:
        return None
    alpha = 1.0
    if fin > 0 and t < start + fin:
        alpha = clamp01((t - start) / fin)
    if fout > 0 and t > end - fout:
        alpha = min(alpha, clamp01((end - t) / fout))
    step = 0
    if ev["ghosts"] and t < start + ev["glitch_seconds"]:
        step = int((t - start) / ev["glitch_seconds"] * 1000) + 1
    return ev["items"], alpha, step


class LayerRenderer:
    """逐帧生成叠加层（RGBA）。画面不变的帧只合成一次，之后直接复用。"""

    def __init__(self, cw: int, ch: int, events: List[dict], statics: List[Item],
                 cover: Optional[Item], cover_seconds: float, cover_fade: float):
        self.w, self.h = cw, ch
        self.events, self.statics = events, statics
        self.cover, self.cover_seconds, self.cover_fade = cover, cover_seconds, cover_fade
        self._cache: Dict[tuple, bytes] = {}

    def _items(self, t: float) -> Tuple[List[Item], tuple, bool]:
        """返回 (要画的元素, 状态键, 是否是稳定画面)。"""
        items: List[Item] = []
        key: tuple = ()
        steady = True
        if self.cover and t < self.cover_seconds:
            alpha = 1.0
            if self.cover_fade > 0 and t > self.cover_seconds - self.cover_fade:
                alpha = clamp01((self.cover_seconds - t) / self.cover_fade)
                steady = False
            items.append((self.cover[0], self.cover[1], self.cover[2], alpha))
            key += ("cover",)
        for ev in self.events:
            state = event_state(ev, t)
            if state is None:
                continue
            ev_items, alpha, step = state
            if step:
                steady = False
                # 入场色散：把青色、橙色分身错位画在两侧，偏移随时间收回
                k = 1.0 - 0.6 * min(1.0, (t - ev["start"]) / ev["glitch_seconds"])
                jitter = (step % 2 * 2 - 1) * round(5 * k)  # 本体逐帧左右抽动
                for spr, ax, ay, _ in ev_items:
                    for ghost, gx, gy in ev["ghosts"]:
                        items.append((ghost, ax + round(gx * k), ay + gy, alpha))
                ev_items = [(spr, x + jitter, y, 1.0) for spr, x, y, _ in ev_items]
            items += [(spr, x, y, alpha) for spr, x, y, _ in ev_items]
            steady = steady and alpha >= 1.0
            key += (ev["id"], step)
        items += self.statics
        return items, key, steady

    def overlay(self, t: float) -> np.ndarray:
        items, _key, _steady = self._items(t)
        return compose(self.w, self.h, items)

    def frame(self, t: float) -> bytes:
        items, key, steady = self._items(t)
        if steady and key in self._cache:
            return self._cache[key]
        data = compose(self.w, self.h, items).tobytes()
        if steady:
            if len(self._cache) >= 6:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = data
        return data


def check_times(spec: dict) -> List[Tuple[str, float]]:
    """质检抽帧时刻：(标签, 秒)。每句台词取中点，此时字幕和配音都在，入场动画已经结束。"""
    lines = spec.get("lines") or []
    if spec["template"] == "T1" or not lines:
        return [("全帧", round(min(1.0, float(spec["duration"]) / 2), 3))]
    unit = "组" if spec["template"] == "T2" else "句"
    return [(f"第{ln['id']:02d}{unit}", round((ln["start"] + ln["end"]) / 2, 3)) for ln in lines]


# ---------------------------------------------------------------- ffmpeg 命令

def shot_duration(shot: dict) -> float:
    return round(float(shot["end"]) - float(shot["start"]), 3)


def background_command(spec: dict, cw: int, ch: int, fps: int, out_path: str) -> List[str]:
    """背景轨：每个镜头按 offset / 时长截取，统一帧率与画幅后拼接。

    叠化（dissolve）以镜头切点为中心各让出半个转场时长，所以转场之后每个镜头仍然
    出现在 spec 安排的时刻，字幕与配音不会相对画面漂移；成片总长不变。
    """
    bg = spec["background"]
    shots = bg["shots"]
    duration = float(spec["duration"])
    xf = float(bg.get("transition_seconds") or 0) if bg.get("transition") == "dissolve" else 0.0
    half = xf / 2
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for i, shot in enumerate(shots):
        take = shot_duration(shot)
        if xf > 0 and len(shots) > 1:
            take += (half if i > 0 else 0) + (half if i < len(shots) - 1 else 0)
        if shot.get("still"):
            cmd += ["-i", shot["path"]]
        else:
            if shot.get("loop") or (xf > 0 and len(shots) > 1):
                cmd += ["-stream_loop", "-1"]  # 素材比镜头短：循环补足
            cmd += ["-ss", f"{float(shot.get('offset', 0)):.3f}", "-t", f"{take:.3f}", "-i", shot["path"]]
    fc: List[str] = []
    for i, shot in enumerate(shots):
        take = shot_duration(shot)
        if xf > 0 and len(shots) > 1:
            take += (half if i > 0 else 0) + (half if i < len(shots) - 1 else 0)
        if shot.get("still"):
            frames = max(1, round(take * fps))
            k = 2  # 先放大到 2 倍再做缓慢推近，画面更细
            fc.append(
                f"[{i}:v]scale={cw * k}:{ch * k}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={cw * k}:{ch * k},zoompan=z='min(zoom+{0.08 / frames:.8f},1.08)':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={cw}x{ch}:fps={fps},"
                f"setpts=N/FRAME_RATE/TB,trim=duration={take:.3f},setpts=PTS-STARTPTS,"
                f"format=yuv420p[v{i}]")
        else:
            fc.append(
                f"[{i}:v]fps={fps},scale={cw}:{ch}:force_original_aspect_ratio=increase,"
                f"crop={cw}:{ch},setsar=1,trim=duration={take:.3f},setpts=PTS-STARTPTS,"
                f"format=yuv420p[v{i}]")
    if len(shots) == 1:
        fc.append("[v0]null[bg]")
    elif xf > 0:
        prev = "v0"
        for i in range(1, len(shots)):
            offset = float(shots[i]["start"]) - half
            fc.append(f"[{prev}][v{i}]xfade=transition=fade:duration={xf}:offset={offset:.3f}[x{i}]")
            prev = f"x{i}"
        fc.append(f"[{prev}]null[bg]")
    else:
        fc.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[bg]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[bg]", "-an", "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", out_path]
    return cmd


def audio_graph(spec: dict, bg_index: int, narr_index: int, narration: Sequence[dict],
                duration: float) -> Tuple[List[str], str]:
    """混音：每句配音对齐到自己的起点并统一响度；BGM 循环、裁到成片时长、淡入淡出；
    有配音时 BGM 在人声出现时自动压低（侧链压缩）。返回 (滤镜片段, 输出标签)。"""
    bgm = spec.get("bgm") or {}
    voice = spec.get("voice") or {}
    parts: List[str] = []
    has_narr = bool(narration)
    if narration:
        for k, ln in enumerate(narration):
            parts.append(f"[{narr_index + k}:a]aresample=48000,aformat=channel_layouts=stereo,"
                         f"loudnorm=I=-16:LRA=7:TP=-1.5,adelay={round(ln['start'] * 1000)}:all=1[a{k}]")
        parts.append("".join(f"[a{k}]" for k in range(len(narration))) +
                     f"amix=inputs={len(narration)}:duration=longest:normalize=0,"
                     f"volume={float(voice.get('volume', 1.0))},apad=whole_dur={duration:.3f},"
                     f"asplit=2[narr][narrmix]")  # 人声一路做侧链、一路进混音，所以要分两路
    if bgm.get("path"):
        fade_in = float(bgm.get("fade_in", 0.6))
        fade_out = float(bgm.get("fade_out", 2.0))
        parts.append(
            f"[{bg_index}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration:.3f},"
            f"volume={float(bgm.get('volume', 0.2))},afade=t=in:st=0:d={fade_in},"
            f"afade=t=out:st={max(0.0, duration - fade_out):.3f}:d={fade_out}[bgm]")
        if has_narr:
            parts.append("[bgm][narr]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[duck]")
            parts.append("[duck][narrmix]amix=inputs=2:duration=first:normalize=0,"
                         "atrim=0:%.3f,alimiter=limit=0.95[aout]" % duration)
        else:
            parts.append("[bgm]anull[aout]")
    elif has_narr:
        parts.append("[narr]alimiter=limit=0.95[aout]")
    else:
        return [], ""
    return parts, "aout"


def final_command(spec: dict, cw: int, ch: int, fps: int, bg_path: str,
                  narration: Sequence[dict], out_path: str) -> List[str]:
    """最终合成：背景 + 管道进来的叠加层 + 混音。叠加层从标准输入读（RGBA 原始帧）。"""
    duration = float(spec["duration"])
    bgm = spec.get("bgm") or {}
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", bg_path,
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cw}x{ch}", "-framerate", str(fps),
           "-i", "pipe:0"]
    bg_index = None
    if bgm.get("path"):
        cmd += ["-stream_loop", "-1", "-i", bgm["path"]]
        bg_index = 2
    narr_index = (bg_index + 1) if bg_index is not None else 2
    for ln in narration:
        cmd += ["-i", ln["audio"]]
    parts, audio_tag = audio_graph(spec, bg_index if bg_index is not None else -1, narr_index,
                                   narration, duration)
    fc = ["[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"] + parts
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]"]
    if audio_tag:
        cmd += ["-map", f"[{audio_tag}]", "-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-an"]
    cmd += ["-t", f"{duration:.3f}", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path]
    return cmd
