#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""找出主体剧情里的停顿点（句子之间），用来决定解说插在哪。

为什么需要它：方案二（H2 文字解说）的解说会**占掉**主体的时间，
插在哪一秒决定了这期片子顺不顺。插在一句话中间，主体原声会被切断，
观众听着像卡带。

qwen3-asr 不给时间戳（mimo / MiniMax asr 也不给），所以这里用「滑窗转写」凑时间：
把一段音频切成若干窗口逐个转写，拼起来就是一份带时间的稿；
再用音频能量在每个句尾附近找最安静的一帧，把落点钉在真正的停顿上。

用法：
    python3 find_pauses.py --src <主体视频> --start 60 --duration 180 \\
        --out /tmp/pauses.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from typing import List, Optional, Tuple

ASR_ENDPOINT = os.environ.get("ASR_ENDPOINT", "http://127.0.0.1:11454")
ASR_MODEL = os.environ.get("ASR_MODEL", "qwen3-asr")


def probe_dur(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def asr(wav: str, endpoint: str, model: str, timeout: int = 120) -> str:
    """调 qwen3-asr 转写一个 wav，返回文字。"""
    boundary = "----dvp" + str(int(time.time() * 1000))
    parts = []
    for name, value in (("file", wav), ("model", model), ("language", "zh")):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n")
    body = b"".join(p.encode("utf-8") for p in parts)
    body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\n".encode()
    body += b"Content-Type: audio/wav\r\n\r\n" + open(wav, "rb").read() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(endpoint.rstrip("/") + "/v1/audio/transcriptions", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise RuntimeError(f"ASR 失败：{e}")
    return (data.get("text") or "").strip()


def window_asr(src: str, start: float, duration: float, win: float, hop: float,
               endpoint: str, model: str) -> List[Tuple[float, str]]:
    """滑窗转写：返回 [(窗口起点, 文字)]。"""
    tmp = tempfile.mkdtemp(prefix="dvp_asr_")
    wav = os.path.join(tmp, "a.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start}", "-t", f"{duration}",
                    "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
    total = probe_dur(wav)
    out: List[Tuple[float, str]] = []
    t = 0.0
    while t < total - 0.2:
        piece = os.path.join(tmp, f"w{int(t * 100)}.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-t", f"{win}",
                        "-i", wav, piece], check=True)
        try:
            txt = asr(piece, endpoint, model)
        except RuntimeError:
            txt = ""
        if txt:
            out.append((round(t, 3), txt))
        os.remove(piece)
        t += hop
    os.remove(wav)
    os.rmdir(tmp)
    return out


def char_times(windows: List[Tuple[float, str]], win: float) -> List[Tuple[float, str]]:
    """把滑窗稿摊成 [(时间, 字)]，时间在窗口内按字数比例插值。"""
    out: List[Tuple[float, str]] = []
    for t0, txt in windows:
        n = len(txt) or 1
        for i, ch in enumerate(txt):
            out.append((t0 + win * (i + 0.5) / n, ch))
    return out


def sentences(times: List[Tuple[float, str]]) -> List[dict]:
    """按句末标点切句，给出每句的时间区间。"""
    end_punct = set("。？！…")
    out: List[dict] = []
    buf: List[Tuple[float, str]] = []
    for t, ch in times:
        buf.append((t, ch))
        if ch in end_punct:
            txt = "".join(c for _, c in buf).strip()
            if txt:
                out.append({"text": txt, "start": round(buf[0][0], 3),
                            "end": round(buf[-1][0], 3)})
            buf = []
    if buf:
        txt = "".join(c for _, c in buf).strip()
        if txt:
            out.append({"text": txt, "start": round(buf[0][0], 3),
                        "end": round(buf[-1][0], 3)})
    return out


def envelope(src: str, start: float, duration: float) -> Tuple[List[float], float]:
    """音频的 RMS 包络（20ms 一格）与采样率。"""
    import numpy as np
    tmp = tempfile.mkdtemp(prefix="dvp_env_")
    wav = os.path.join(tmp, "a.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start}", "-t", f"{duration}",
                    "-i", src, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
    import wave
    with wave.open(wav, "rb") as w:
        n, sr = w.getnframes(), w.getframerate()
        raw = w.readframes(n)
    pcm = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    hop = int(sr * 0.02)
    frames = len(pcm) // hop
    env = [float(np.sqrt((pcm[i * hop:(i + 1) * hop] ** 2).mean() + 1e-12)) for i in range(frames)]
    os.remove(wav)
    os.rmdir(tmp)
    return env, 0.02


def quietest(env: List[float], step: float, t: float, window: float) -> float:
    """在 t 附近 ±window 秒内找最安静的一刻。"""
    lo = max(0, int((t - window) / step))
    hi = min(len(env), int((t + window) / step) + 1)
    if hi <= lo:
        return t
    best = lo
    for i in range(lo, hi):
        if env[i] < env[best]:
            best = i
    return round(best * step, 3)


def main() -> int:
    ap = argparse.ArgumentParser(description="找出主体剧情的停顿点")
    ap.add_argument("--src", required=True, help="主体视频")
    ap.add_argument("--start", type=float, default=0.0, help="从第几秒开始")
    ap.add_argument("--duration", type=float, default=120.0, help="看多长")
    ap.add_argument("--win", type=float, default=4.0, help="转写窗口长度（秒）")
    ap.add_argument("--hop", type=float, default=2.0, help="窗口步长（秒）")
    ap.add_argument("--endpoint", default=ASR_ENDPOINT)
    ap.add_argument("--model", default=ASR_MODEL)
    ap.add_argument("--out", default=None, help="输出 JSON")
    ap.add_argument("--quiet-window", type=float, default=1.2,
                    help="在句尾附近找安静点的范围（±秒）")
    opts = ap.parse_args()

    try:
        windows = window_asr(opts.src, opts.start, opts.duration, opts.win, opts.hop,
                             opts.endpoint, opts.model)
    except RuntimeError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    if not windows:
        print("错误：没有转写出任何内容", file=sys.stderr)
        return 2

    times = char_times(windows, opts.win)
    sents = sentences(times)
    env, step = envelope(opts.src, opts.start, opts.duration)

    print("=" * 72)
    for s in sents:
        pause = quietest(env, step, s["end"], opts.quiet_window)
        s["pause"] = pause
        print(f"  {s['start']:7.2f} → {s['end']:7.2f}  (停顿 {pause:7.2f})  {s['text'][:46]}")
    print("=" * 72)

    if opts.out:
        with open(opts.out, "w", encoding="utf-8") as f:
            json.dump({"src": opts.src, "start": opts.start, "duration": opts.duration,
                       "sentences": sents}, f, ensure_ascii=False, indent=2)
        print(f"已写入 {opts.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
