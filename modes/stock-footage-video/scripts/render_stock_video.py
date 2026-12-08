#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渲染：按 spec.json 合成成片。

用法（在技能根目录执行）：
    python3 modes/stock-footage-video/scripts/render_stock_video.py --work <作品名>            # 出片
    python3 modes/stock-footage-video/scripts/render_stock_video.py --work <作品名> --dry-run  # 只看文字位置

两步合成：
  1. 背景轨   <作品>/temp/bg.mp4      素材按镜头截取、统一画幅后拼接（硬切 / 叠化 / 静帧缓推）
  2. 成片     <作品名>-成片-vN.mp4    背景上叠封面、Logo、文字（逐帧从管道送进 ffmpeg），再混配音与 BGM
渲染前先校验 spec（字号下限、文字不出画、镜头首尾相接、素材与音频齐全），不达标直接报错，不出片。
质检抽帧（每句台词的中点）与一张 12 格总览写到 <作品>/temp/preview/，出片后要看。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from typing import List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402

from _sf_common import (  # noqa: E402
    P,
    SpecError,
    basis_px,
    get_template,
    load_templates,
    next_output_path,
    probe,
)
from _sf_render import (  # noqa: E402
    Item,
    LayerRenderer,
    add_overlays,
    background_command,
    build_events,
    check_times,
    final_command,
)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="按 spec.json 合成成片：背景轨 → 叠文字 → 混音")
    ap.add_argument("--work", help="作品名（不写则读环境变量 DVP_WORK）")
    ap.add_argument("--spec", help="直接指定 spec.json；不写则用 <作品>/temp/spec.json")
    ap.add_argument("--dry-run", action="store_true",
                    help="不编码，只把每句台词的文字层存成预览图，用来核对位置")
    ap.add_argument("--no-previews", action="store_true", help="出片后不抽质检帧")
    return ap.parse_args(argv)


def locate(opts: argparse.Namespace) -> Tuple[str, str, str]:
    """返回 (spec 路径, temp 目录, 作品目录)。"""
    if opts.spec:
        spec_path = os.path.abspath(opts.spec)
        temp_dir = os.path.dirname(spec_path)
        return spec_path, temp_dir, os.path.dirname(temp_dir)
    work = opts.work or os.environ.get("DVP_WORK")
    if not work:
        raise SpecError("需要 --work <作品名>（或用 --spec 指定 spec.json）")
    temp_dir = P.temp_dir(work)
    return os.path.join(temp_dir, "spec.json"), temp_dir, P.work_dir(work)


def narration_tracks(spec: dict) -> List[dict]:
    """要混进成片的配音：spec 里有音色、且这句有音频文件才算。"""
    if not spec.get("voice"):
        return []
    return [ln for ln in spec.get("lines") or [] if ln.get("audio") and os.path.isfile(ln["audio"])]


def validate(spec: dict, events: List[dict], statics: List[Item], narration: List[dict],
             cw: int, ch: int, check_audio: bool = True) -> List[str]:
    """渲染前的硬性检查；不达标抛 SpecError。返回给人看的提醒。dry-run 只看版面，不查配音。"""
    duration = float(spec["duration"])
    shots = spec["background"]["shots"]
    if duration <= 0:
        raise SpecError("成片时长必须大于 0")
    if not shots:
        raise SpecError("spec 里没有镜头：请重新运行 plan_stock_video.py")
    cursor = 0.0
    for i, shot in enumerate(shots, 1):
        if not os.path.isfile(shot["path"]):
            raise SpecError(f"第 {i} 个镜头的素材不存在：{shot['path']}")
        if abs(float(shot["start"]) - cursor) > 0.02:
            raise SpecError(f"第 {i} 个镜头从 {float(shot['start']):.2f}s 开始，但上一镜结束于 {cursor:.2f}s："
                            f"镜头没有首尾相接，请重新规划")
        if float(shot["end"]) - float(shot["start"]) < 0.1:
            raise SpecError(f"第 {i} 个镜头不足 0.1 秒，请重新规划")
        cursor = float(shot["end"])
    if abs(cursor - duration) > 0.05:
        raise SpecError(f"镜头总长 {cursor:.2f}s，与成片时长 {duration:.2f}s 对不上：请重新规划")

    lines = spec.get("lines") or []
    if check_audio and spec.get("voice") and len(narration) < len(lines):
        lost = [ln["id"] for ln in lines if ln not in narration]
        raise SpecError(f"第 {lost} 句还没有配音音频：先运行 tts_voiceover.py，"
                        f"再重新运行 plan_stock_video.py 更新时间线")

    limits = load_templates()["limits"]
    min_px = basis_px(float(limits["min_font_pct"]), cw, ch)
    unit = "组" if spec["template"] == "T2" else "句"
    texts = [(f"第 {ev['id']} {unit}「{ev['label']}」", spr, ax, ay)
             for ev in events for spr, ax, ay, _ in ev["items"]]
    texts += [("常驻文字", spr, ax, ay) for spr, ax, ay, _ in statics if spr.role]
    warnings: List[str] = []
    roles = set()
    for label, spr, ax, ay in texts:
        if spr.size_px < min_px:
            raise SpecError(f"{label} 字号 {spr.size_px}px，低于下限 {min_px}px"
                            f"（画布高的 {limits['min_font_pct']}%）")
        roles.add(spr.role)
        x0, y0, x1, y1 = spr.ink_box(ax, ay)
        if x0 < 0 or y0 < 0 or x1 > cw or y1 > ch:
            raise SpecError(f"{label} 超出画面：墨迹 ({x0},{y0})–({x1},{y1})，画布 {cw}x{ch}：删字或拆行")
        if x0 < cw * 0.02 or x1 > cw * 0.98:
            warnings.append(f"{label} 距左右边缘不到 2%")
    if len(roles) > int(limits["max_fonts_per_work"]):
        raise SpecError(f"全片用了 {len(roles)} 种字体（{', '.join(sorted(roles))}），"
                        f"超过上限 {limits['max_fonts_per_work']}")
    return warnings


def log_tail(path: str, lines: int = 6) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:]).strip()
    except OSError:
        return ""


def render_background(spec: dict, cw: int, ch: int, fps: int, bg_path: str, log_path: str) -> None:
    cmd = background_command(spec, cw, ch, fps, bg_path)
    with open(log_path, "a", encoding="utf-8") as log:
        code = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=log).returncode
    if code != 0:
        raise SpecError(f"背景轨合成失败，日志末尾：\n{log_tail(log_path)}")


def render_final(spec: dict, cw: int, ch: int, fps: int, bg_path: str, narration: List[dict],
                 renderer: LayerRenderer, out_path: str, log_path: str) -> None:
    """文字层逐帧写进 ffmpeg 的标准输入；ffmpeg 负责叠加与编码，背压自然控制节奏。"""
    cmd = final_command(spec, cw, ch, fps, bg_path, narration, out_path)
    total = max(1, round(float(spec["duration"]) * fps))
    started = time.time()
    with open(log_path, "a", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log)
        try:
            assert proc.stdin is not None
            for n in range(total):
                proc.stdin.write(renderer.frame(n / fps))
                done = n + 1
                if done % max(1, total // 10) == 0 or done == total:
                    speed = done / max(0.001, time.time() - started)
                    print(f"  已合成 {done}/{total} 帧（{speed:.0f} 帧/秒）", flush=True)
            proc.stdin.close()
        except BrokenPipeError:
            pass  # ffmpeg 先退出了，原因在日志里
        except KeyboardInterrupt:
            proc.kill()
            proc.wait()
            raise
        code = proc.wait()
    if code != 0:
        if os.path.exists(out_path):
            os.remove(out_path)  # 不留半截成片
        raise SpecError(f"成片合成失败，日志末尾：\n{log_tail(log_path)}")


def save_overlay(arr, path: str, cw: int, ch: int) -> None:
    """把透明背景的文字层压在中灰底上存图（dry-run 用）。"""
    im = Image.new("RGBA", (cw, ch), (52, 52, 52, 255))
    im.alpha_composite(Image.fromarray(arr, "RGBA"))
    im.convert("RGB").save(path, quality=88)


def extract_frame(video: str, t: float, path: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{t:.3f}",
                    "-i", video, "-frames:v", "1", "-vf", "scale=iw/2:-2", "-q:v", "3", path],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def save_previews(out_path: str, spec: dict, marks: List[Tuple[str, float]], preview_dir: str) -> None:
    """质检图：一张 12 格总览 + 每句台词中点各一张。"""
    os.makedirs(preview_dir, exist_ok=True)
    sheet = os.path.join(preview_dir, "总览-12格.jpg")
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", out_path, "-vf",
                    f"fps=12/{float(spec['duration']):.3f},scale=iw/4:-2,tile=4x3:padding=4:color=black",
                    "-frames:v", "1", "-q:v", "3", sheet], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for label, t in marks:
        extract_frame(out_path, t, os.path.join(preview_dir, f"{label}.jpg"))


def main(argv: Optional[List[str]] = None) -> int:
    opts = parse_args(argv)
    try:
        spec_path, temp_dir, work_dir = locate(opts)
        if not os.path.exists(spec_path):
            raise SpecError(f"找不到 {spec_path}：先运行 plan_stock_video.py 生成规格")
        with open(spec_path, "r", encoding="utf-8") as f:
            spec = json.load(f)
        work = spec.get("work") or opts.work or "未命名作品"
        tpl = get_template(spec["template"])
        cw, ch, fps = int(spec["canvas"]["width"]), int(spec["canvas"]["height"]), int(spec["canvas"]["fps"])
        bgm = spec.get("bgm") or {}
        if bgm.get("path") and not os.path.isfile(bgm["path"]):
            raise SpecError(f"BGM 文件不存在：{bgm['path']}，请重新规划")

        events, statics = build_events(spec, tpl, cw, ch)
        statics, cover, cover_seconds, cover_fade = add_overlays(spec, tpl, statics, cw, ch)
        narration = narration_tracks(spec)
        warnings = validate(spec, events, statics, narration, cw, ch, check_audio=not opts.dry_run)
        renderer = LayerRenderer(cw, ch, events, statics, cover, cover_seconds, cover_fade)
        marks = check_times(spec)
        preview_dir = os.path.join(temp_dir, "preview")

        print(f"【{spec['template']} {tpl['name']}】{cw}x{ch} · {fps}fps · {float(spec['duration']):.1f} 秒 · "
              f"{len(spec['background']['shots'])} 个镜头 · {len(narration)} 句配音")
        for w in warnings:
            print(f"  ！{w}")

        if opts.dry_run:
            os.makedirs(preview_dir, exist_ok=True)
            for label, t in marks:
                save_overlay(renderer.overlay(t), os.path.join(preview_dir, f"文字层-{label}.jpg"), cw, ch)
            print(f"\n预览：{preview_dir}（{len(marks)} 张，灰底 = 背景位置，只看文字）")
            return 0

        os.makedirs(work_dir, exist_ok=True)
        log_path = os.path.join(temp_dir, "render.log")
        with open(log_path, "w", encoding="utf-8"):
            pass
        bg_path = os.path.join(temp_dir, "bg.mp4")
        out_path = next_output_path(work, spec.get("output"), work_dir)

        print("① 合成背景轨…", flush=True)
        render_background(spec, cw, ch, fps, bg_path, log_path)
        print("② 叠文字、混音、编码…", flush=True)
        render_final(spec, cw, ch, fps, bg_path, narration, renderer, out_path, log_path)

        info = probe(out_path)
        gap = abs(info["duration"] - float(spec["duration"]))
        if gap > 0.15 or (info["width"], info["height"]) != (cw, ch):
            raise SpecError(f"成片自检不通过：实际 {info['width']}x{info['height']} {info['duration']:.2f}s，"
                            f"应为 {cw}x{ch} {float(spec['duration']):.2f}s")
        if (bgm.get("path") or narration) and not info["has_audio"]:
            raise SpecError("成片自检不通过：没有音轨")

        print(f"\n成片：{out_path}（{os.path.getsize(out_path) / 1e6:.1f} MB）")
        print(f"      {info['width']}x{info['height']} · {info['duration']:.2f} 秒 · "
              f"{'有音轨' if info['has_audio'] else '无音轨'}")
        if not opts.no_previews:
            save_previews(out_path, spec, marks, preview_dir)
            print(f"质检：{preview_dir}（总览-12格.jpg + 每句中点各一张）——逐张看文字位置、换行与画面")
        return 0
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130
    except (SpecError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
