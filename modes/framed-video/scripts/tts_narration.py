#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「我的解说」配音（本地 qwen3-tts 音色克隆）。

方案二（H2 文字解说）里，主体播到需要解释的地方就插一段解说。
解说音频由本脚本按 plan 里的 narration[].text 逐段生成，用「地缘-深沉」音色克隆。

TTS 服务：本地 vllm11455 上的 qwen3-tts（voiceclone 任务）。
参考音频先截一段、落成容器可见路径，再按容器路径传过去；容器路径不可用时回落到 base64。

用法：
    python3 tts_narration.py --plan <plan.H2.json> --outdir <目录>
    python3 tts_narration.py --plan <plan.H2.json> --outdir <目录> --only 1,3

产物：
    <outdir>/解说01.wav …        每段一个文件（已裁掉首尾静音、压短句内停顿、按目标语速提速）
    <outdir>/narration.json       [{id, text, file, duration, tempo}]

接口说明以 references/mimo-tts-guide.md 为准（云端路径）；本地 qwen3-tts 的接口形如：
    POST {endpoint}/v1/audio/speech
    {"model": "qwen3-tts-voiceclone", "input": "...", "ref_audio": "<路径或base64>",
     "ref_text": "...", "language": "Chinese", "response_format": "wav"}
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from typing import List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DEFAULT_VOICE = os.path.join(SKILL, "voices", "地缘-深沉.wav")
DEFAULT_ENDPOINT = "http://127.0.0.1:11455"
DEFAULT_MODEL = "qwen3-tts-voiceclone"
DEFAULT_REF_TEXT = ("最主要的目的是要实现经济的政治的民族的地位平等。"
                    "在民族方面说，大明帝国的建立已经使汉族成为统治民族")
# 参考音频要先落到容器看得见的目录（vllm11455 把宿主的 refs 挂到容器 /refs）
DEFAULT_REF_HOST_DIR = "/home/cfcloud/webapp/docker/vllm11455/refs"
DEFAULT_REF_CONTAINER_DIR = "/refs"

# 整理规则的版本号：写进 narration.json，规则变了就对已有音频重新整理
TIDY_VERSION = 1


def load_keys() -> dict:
    out = {}
    try:
        text = open(KEY_FILE, "r", encoding="utf-8").read()
    except OSError:
        return out
    for line in text.splitlines():
        m = re.match(r"^\s*[-*]\s*([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\s*[:=]\s*(\S+)\s*$", line)
        if m:
            out[m.group(1) + "." + m.group(2)] = m.group(3)
    return out


def probe_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, timeout=60)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def visible_len(text: str) -> int:
    """可见字符数（去掉空白与标点），用来算语速。"""
    return len(re.sub(r"[\s，。！？；：、,.!?;:「」『』“”\"'（）()【】…—\-]", "", text))


def synthesize(text: str, ref_audio: str, ref_text: str, model: str, endpoint: str,
               language: str = "Chinese", retries: int = 3) -> bytes:
    """调本地 qwen3-tts 生成一段解说，返回 WAV 字节。

    ref_audio 可以是容器内路径（/refs/xxx.wav）、宿主机路径或 data:audio URI；
    服务端三种都收。
    """
    body = {
        "model": model,
        "input": text,
        "ref_audio": ref_audio,
        "ref_text": ref_text,
        "language": language,
        "response_format": "wav",
    }
    payload = json.dumps(body).encode("utf-8")
    url = endpoint.rstrip("/") + "/v1/audio/speech"
    last = ""
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=payload, headers={
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                data = r.read()
            if not data or data[:4] != b"RIFF":
                raise RuntimeError(f"返回的不是 WAV：{data[:120]!r}")
            return data
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:240]}"
            if e.code in (400, 404, 422):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as e:
            last = f"{type(e).__name__}: {e}"
        if i < retries:
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"合成失败（已重试）：{last}")


def prepare_ref(src: str, seconds: float, host_dir: str, container_dir: str,
                name: str = "地缘-深沉-克隆参考") -> Tuple[str, str]:
    """把参考音频截一段，落到容器看得见的目录。

    返回 (传给服务的 ref_audio 值, 说明)。容器路径拿不到时回落到 base64 data URI。
    """
    os.makedirs(host_dir, exist_ok=True)
    host_path = os.path.join(host_dir, f"{name}.wav")
    if not os.path.exists(host_path):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", f"{seconds}",
                        "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", host_path],
                       check=True)
    container_path = f"{container_dir.rstrip('/')}/{name}.wav"
    return container_path, f"克隆 {os.path.basename(src)}（前 {seconds:g} 秒）"


def tidy_speech(path: str, max_pause: float = 0.35, target_rate: float = 4.2,
                chars: int = 0, max_tempo: float = 1.35,
                threshold_db: float = -45.0, keep_head: float = 0.04,
                keep_tail: float = 0.10) -> Tuple[float, float]:
    """整理一段配音，就地改写，返回 (整理后时长秒, 提速倍率)。

    TTS 输出首尾常带 0.1–0.3 秒静音，句中也冒出长停顿，不整理节奏会拖：
      1. 首尾各留几十毫秒余量，其余静音裁掉；
      2. 句内超过 max_pause 的停顿压到 max_pause 秒（切口都落在静音里）；
      3. 比目标语速慢时用 atempo 提速不变调，最多提到 max_tempo 倍——
         mimo 每次生成的语速都不同，光靠风格指令管不住。
    """
    try:
        import numpy as np
    except ImportError:
        return probe_duration(path), 1.0
    with wave.open(path, "rb") as w:
        params = w.getparams()
        raw = w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return probe_duration(path), 1.0
    pcm = np.frombuffer(raw, dtype="<i2")
    sr, ch = params.framerate, params.nchannels
    step = max(1, round(sr * 0.01))
    win = step * ch
    frames = len(pcm) // win
    if frames < 2:
        return probe_duration(path), 1.0
    mono = pcm[:frames * win].reshape(frames, win).astype(np.float32) / 32768.0
    loud = 20 * np.log10(np.maximum(np.sqrt((mono ** 2).mean(axis=1)), 1e-9)) > threshold_db
    idx = np.flatnonzero(loud)
    if not len(idx):
        return probe_duration(path), 1.0
    first, last = int(idx[0]), int(idx[-1]) + 1
    a = max(0, first * win - round(keep_head * sr) * ch)
    b = min(len(pcm), last * win + round(keep_tail * sr) * ch)
    keep: List[Tuple[int, int]] = [(a, b)]
    if max_pause > 0:
        limit = max(1, round(max_pause / 0.01))
        edges = np.diff(np.concatenate(([0], loud[first:last].astype(np.int8), [0])))
        starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        keep, cur = [], a
        for run_end, run_start in zip(ends[:-1], starts[1:]):
            if run_start - run_end <= limit:
                continue
            x = (first + run_end + limit - limit // 2) * win
            y = (first + run_start - limit // 2) * win
            keep.append((cur, x))
            cur = y
        keep.append((cur, b))
    cut = np.concatenate([pcm[x:y] for x, y in keep if y > x])
    fade = min(len(cut) // (2 * ch), round(sr * 0.01) * ch)
    if fade:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        cut[:fade] = (cut[:fade] * ramp).astype(np.int16)
        cut[-fade:] = (cut[-fade:] * ramp[::-1]).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setparams(params)
        w.writeframes(cut.tobytes())
    duration = len(cut) / (sr * ch)
    tempo = 1.0
    rate = chars / duration if (target_rate > 0 and chars > 0 and duration > 0) else target_rate
    if rate and rate < target_rate * 0.97:      # 慢 3% 以上才提速，说得快的不放慢
        tempo = min(max_tempo, target_rate / rate)
        tmp = path + ".tempo.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-filter:a",
                        f"atempo={tempo:.4f}", tmp], check=True)
        os.replace(tmp, path)
        duration = probe_duration(path)
    return duration, tempo


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="按 H2 方案生成解说配音")
    ap.add_argument("--plan", required=True, help="H2 的 plan.json")
    ap.add_argument("--outdir", required=True, help="解说音频输出目录")
    ap.add_argument("--voice", default=DEFAULT_VOICE, help="克隆参考音频 .wav")
    ap.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="qwen3-tts 服务地址")
    ap.add_argument("--model", default=DEFAULT_MODEL, help="模型名")
    ap.add_argument("--ref-seconds", type=float, default=17.42, help="参考音频取前几秒")
    ap.add_argument("--ref-text", default=DEFAULT_REF_TEXT, help="参考音频对应的文本")
    ap.add_argument("--ref-host-dir", default=DEFAULT_REF_HOST_DIR, help="宿主侧暂存目录")
    ap.add_argument("--ref-container-dir", default=DEFAULT_REF_CONTAINER_DIR,
                    help="容器侧目录（要和服务端挂载一致）")
    ap.add_argument("--language", default="Chinese")
    ap.add_argument("--only", default=None, help="只生成这些编号，如 1,3")
    ap.add_argument("--force", action="store_true", help="已有音频也重新生成")
    ap.add_argument("--target-rate", type=float, default=4.2, help="目标语速（字/秒）")
    ap.add_argument("--max-pause", type=float, default=0.35, help="句内停顿上限（秒）")
    opts = ap.parse_args(argv)

    try:
        plan = json.load(open(opts.plan, "r", encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"错误：读不到 plan：{e}", file=sys.stderr)
        return 2
    items = plan.get("narration") or []
    if not items:
        print("plan 里没有 narration 段", file=sys.stderr)
        return 2
    if not os.path.isfile(opts.voice):
        print(f"错误：音色参考不存在：{opts.voice}", file=sys.stderr)
        return 2

    ref_value, voice_note = prepare_ref(opts.voice, opts.ref_seconds,
                                         opts.ref_host_dir, opts.ref_container_dir)

    os.makedirs(opts.outdir, exist_ok=True)
    only = {int(x) for x in (opts.only or "").split(",") if x.strip().isdigit()}
    tl_path = os.path.join(opts.outdir, "narration.json")
    timeline = {}
    if os.path.exists(tl_path):
        try:
            timeline = {int(x["id"]): x for x in json.load(open(tl_path, encoding="utf-8"))
                        if x.get("text")}
        except (OSError, json.JSONDecodeError):
            timeline = {}

    print(f"音色：{voice_note}｜服务 {opts.endpoint}｜模型 {opts.model}｜"
          f"目标语速 {opts.target_rate:g} 字/秒｜句内停顿上限 {opts.max_pause:g} 秒")
    for it in items:
        nid = int(it.get("id", 0))
        text = (it.get("text") or "").strip()
        if not text:
            continue
        if only and nid not in only:
            continue
        path = os.path.join(opts.outdir, f"解说{nid:02d}.wav")
        done = timeline.get(nid)
        if not opts.force and done and done.get("text") == text and os.path.exists(path):
            print(f"  · {nid:2d} 已存在（{done['duration']:.2f}s）  {text}")
            continue
        data = synthesize(text, ref_value, opts.ref_text, opts.model,
                          opts.endpoint, opts.language)
        with open(path, "wb") as f:
            f.write(data)
        dur, tempo = tidy_speech(path, opts.max_pause, opts.target_rate,
                                  visible_len(text))
        rate = visible_len(text) / dur if dur else 0.0
        timeline[nid] = {"id": nid, "text": text, "file": path,
                         "duration": round(dur, 3), "tempo": round(tempo, 3),
                         "tidy": TIDY_VERSION}
        print(f"  ✓ {nid:2d} {dur:5.2f}s  {rate:.1f} 字/秒  提速 {tempo:.2f}x  {text}")
        with open(tl_path, "w", encoding="utf-8") as f:
            json.dump(sorted(timeline.values(), key=lambda x: x["id"]), f,
                      ensure_ascii=False, indent=2)

    print(f"\n解说目录：{opts.outdir}")
    print(f"时间线：{tl_path}")
    print("下一步：python3 render_scheme_narration.py --plan <plan.json> --outdir <输出目录>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
