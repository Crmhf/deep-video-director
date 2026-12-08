#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配音：按 spec.json 里的台词逐句生成语音（mimo 音色克隆），并记录每句的真实时长。

用法（在技能根目录执行）：
    python3 modes/stock-footage-video/scripts/tts_voiceover.py --work <作品名> [--force]

读 <作品名>/temp/spec.json 的 voice 与 lines，逐句调用 mimo：
    克隆音色  audio.voice = data:audio/wav;base64,<参考音频>     （默认 voices/地缘-深沉.wav）
    内置音色  audio.voice = 音色名（如 白桦），用 --voice builtin:白桦 切换
产物：
    <作品名>/temp/audio/台词01.wav …      每句一个文件（已裁掉首尾静音、压短句内过长停顿、比参考片慢的提速到接近参考语速）
    <作品名>/temp/audio/timeline.json     [{id, text, file, duration, tidy}]
跑完后重新执行 plan_stock_video.py，时间线就会改用真实时长。

真实调用方式以 references/mimo-tts-guide.md 为准：POST {baseUrl}/v1/chat/completions，
messages 的 user 放风格指令、assistant 放要合成的文本。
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
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _sf_common import (  # noqa: E402
    P,
    SpecError,
    get_template,
    load_keys,
    probe,
    service_endpoints,
    visible_len,
)

# 整理规则的版本号：写进 timeline.json，规则变了就对已有音频重新整理
TIDY_VERSION = 3


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="按 spec.json 逐句生成配音，并记录真实时长")
    ap.add_argument("--work", help="作品名（不写则读环境变量 DVP_WORK）")
    ap.add_argument("--voice", help="临时改音色：参考音频 .wav，或 builtin:音色名")
    ap.add_argument("--style", help="临时改配音风格指令")
    ap.add_argument("--only", help="只生成这些句，逗号分隔的编号，如 1,3,5")
    ap.add_argument("--force", action="store_true", help="已有音频的句子也重新生成")
    ap.add_argument("--workers", type=int, default=3, help="并发数，默认 3")
    ap.add_argument("--ref-seconds", type=float, default=0.0,
                    help="只取参考音频的前 N 秒做克隆（0=整段）。参考音频很大时用它减小请求体")
    ap.add_argument("--max-pause", type=float,
                    help="句内停顿超过多少秒就压短（默认取模板 timing.max_pause；0 = 不压）")
    ap.add_argument("--target-rate", type=float,
                    help="目标语速（字/秒），比它慢的句子会被提速；默认取模板 timing.chars_per_second")
    ap.add_argument("--no-tempo", action="store_true", help="不调整语速，TTS 生成多快就用多快")
    return ap.parse_args(argv)


def trim_reference(src: str, seconds: float, work: str) -> str:
    """把参考音频截成前 N 秒的临时文件；原音频不动。"""
    out_dir = P.material_dir(work, "audio")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, f"参考音频-前{seconds:g}秒.wav")
    if not os.path.exists(dst):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", f"{seconds}", dst], check=True)
    return dst


def build_voice_payload(ref: Optional[str], builtin: Optional[str], ref_seconds: float, work: str
                        ) -> Tuple[str, str]:
    """返回 (voice 参数值, 说明)。"""
    if builtin:
        return builtin, f"内置音色 {builtin}"
    if not ref or not os.path.isfile(ref):
        raise SpecError(f"参考音频不存在：{ref}")
    path = trim_reference(ref, ref_seconds, work) if ref_seconds else ref
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    return "data:audio/wav;base64," + data, f"克隆 {os.path.basename(ref)}"


def synthesize(text: str, voice: str, style: str, model: str, cfg: dict, api_key: str,
               retries: int = 3) -> bytes:
    """调 mimo 生成一句，返回 WAV 字节。"""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": style}, {"role": "assistant", "content": text}],
        "audio": {"format": "wav", "voice": voice},
    }
    payload = json.dumps(body).encode("utf-8")
    url = cfg["baseUrl"] + cfg.get("endpoints", {}).get("chat", "/v1/chat/completions")
    last = ""
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=payload, headers={
                "Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
            with urllib.request.urlopen(req, timeout=180) as r:
                resp = json.load(r)
            data = ((resp.get("choices") or [{}])[0].get("message") or {}).get("audio", {}).get("data")
            if not data:
                raise SpecError(f"mimo 没有返回音频数据：{json.dumps(resp, ensure_ascii=False)[:200]}")
            return base64.b64decode(data)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:240]
            last = f"HTTP {e.code} {detail}"
            if e.code in (400, 401, 403, 422):  # 请求本身的问题，重试没有意义
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
            last = f"{type(e).__name__}: {e}"
        if i < retries:
            time.sleep(3 * (i + 1))
    raise SpecError(f"mimo 合成失败（已重试）：{last}")


def tidy_speech(path: str, max_pause: float = 0.0, target_rate: float = 0.0, chars: int = 0,
                max_tempo: float = 1.35, threshold_db: float = -48.0,
                keep_head: float = 0.05, keep_tail: float = 0.1) -> Tuple[float, float]:
    """整理一句配音，就地改写，返回 (整理后的时长秒, 提速倍率)。

    TTS 输出首尾常带 0.1–0.3 秒静音，句中也时会冒出 1 秒以上的停顿，不整理的话节奏会拖。
      1. 首尾各留几十毫秒余量，其余静音裁掉；
      2. max_pause > 0 时把句内超过它的停顿压到 max_pause 秒（切口都在静音里）；
      3. target_rate > 0 且这句比目标语速（字/秒）慢时，用 atempo 变速不变调提到接近目标，
         最多提到 max_tempo 倍——mimo 的语速每次生成都不同，光靠风格指令管不住。
    可以重复执行。不是 16 位 PCM、或没有 numpy 时原样返回当前时长。
    """
    try:
        import numpy as np
    except ImportError:
        return probe(path)["duration"], 1.0
    with wave.open(path, "rb") as w:
        params = w.getparams()
        raw = w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return probe(path)["duration"], 1.0
    pcm = np.frombuffer(raw, dtype="<i2")
    sr, ch = params.framerate, params.nchannels
    step = max(1, round(sr * 0.01))
    win = step * ch
    frames = len(pcm) // win
    if frames < 2:
        return probe(path)["duration"], 1.0
    mono = pcm[:frames * win].reshape(frames, win).astype(np.float32) / 32768.0
    loud = 20 * np.log10(np.maximum(np.sqrt((mono ** 2).mean(axis=1)), 1e-9)) > threshold_db
    idx = np.flatnonzero(loud)
    if not len(idx):
        return probe(path)["duration"], 1.0
    first, last = int(idx[0]), int(idx[-1]) + 1
    a = max(0, first * win - round(keep_head * sr) * ch)
    b = min(len(pcm), last * win + round(keep_tail * sr) * ch)
    keep: List[Tuple[int, int]] = [(a, b)]
    if max_pause > 0:
        limit = max(1, round(max_pause / 0.01))
        edges = np.diff(np.concatenate(([0], loud[first:last].astype(np.int8), [0])))
        starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        keep, cur = [], a
        for run_end, run_start in zip(ends[:-1], starts[1:]):  # 每一段夹在两次发声之间的静音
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
    if rate < target_rate * 0.97:  # 比目标慢 3% 以上才提速；说得快的不放慢
        tempo = min(max_tempo, target_rate / rate)
        tmp = path + ".tempo.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-filter:a",
                        f"atempo={tempo:.4f}", tmp], check=True)
        os.replace(tmp, path)
        duration = probe(path)["duration"]
    return duration, tempo


def main(argv: Optional[List[str]] = None) -> int:
    opts = parse_args(argv)
    try:
        work = opts.work or os.environ.get("DVP_WORK")
        if not work:
            raise SpecError("需要 --work <作品名>（或设置环境变量 DVP_WORK）")
        spec_path = os.path.join(P.temp_dir(work), "spec.json")
        if not os.path.exists(spec_path):
            raise SpecError(f"找不到 {spec_path}：先运行 plan_stock_video.py 生成规格")
        with open(spec_path, "r", encoding="utf-8") as f:
            spec = json.load(f)
        lines = [ln for ln in spec.get("lines") or [] if ln.get("text")]
        if not lines:
            raise SpecError(f"spec 里没有台词：{spec.get('template')} 不需要配音" if spec.get("template") == "T1"
                            else "spec 里没有台词")
        voice_cfg = dict(spec.get("voice") or {})
        if opts.voice:
            if opts.voice.startswith("builtin:"):
                voice_cfg.update(builtin=opts.voice.split(":", 1)[1], ref=None)
            else:
                voice_cfg.update(builtin=None, ref=opts.voice)
        if not voice_cfg.get("ref") and not voice_cfg.get("builtin"):
            raise SpecError("spec 里没有配音音色：规划时用 --voice 指定参考音频，或 builtin:音色名")
        style = opts.style or voice_cfg.get("style") or ""
        voice, voice_note = build_voice_payload(voice_cfg.get("ref"), voice_cfg.get("builtin"),
                                                opts.ref_seconds, work)
        timing = get_template(spec["template"]).get("timing") or {}
        max_pause = opts.max_pause
        if max_pause is None:  # 不指定就用模板给的句内停顿上限
            max_pause = float(timing.get("max_pause", 0.0))
        target_rate = 0.0 if opts.no_tempo else float(opts.target_rate or timing.get("chars_per_second", 0.0))
        max_tempo = float(timing.get("max_tempo", 1.35))

        cfg = service_endpoints("mimo")
        api_key = load_keys().get("mimo.apiKey", "")
        if not api_key:
            raise SpecError("缺少 mimo.apiKey：在 ak/key.md 加一行 `- mimo.apiKey: <Key>`")
        model = cfg.get("models", {}).get("voiceClone" if not voice_cfg.get("builtin") else "tts",
                                          "mimo-v2.5-tts-voiceclone")

        only = {int(x) for x in (opts.only or "").split(",") if x.strip().isdigit()}
        audio_dir = P.material_dir(work, "audio")
        os.makedirs(audio_dir, exist_ok=True)
        timeline_path = os.path.join(audio_dir, "timeline.json")
        timeline: Dict[int, dict] = {}
        if os.path.exists(timeline_path):
            with open(timeline_path, "r", encoding="utf-8") as f:
                timeline = {int(x["id"]): x for x in json.load(f) if x.get("text")}
        # 旧版脚本整理过的音频（或没整理过）：按当前规则再整理一遍并更新时长；本函数可重复执行
        retrimmed = False
        for item in timeline.values():
            if item.get("tidy") == TIDY_VERSION or not os.path.isfile(item.get("file", "")):
                continue
            item["duration"] = round(tidy_speech(item["file"], max_pause, target_rate,
                                                 visible_len(item["text"]), max_tempo)[0], 3)
            item["tidy"] = TIDY_VERSION
            retrimmed = True
        if retrimmed:
            with open(timeline_path, "w", encoding="utf-8") as f:
                json.dump(sorted(timeline.values(), key=lambda x: x["id"]), f,
                          ensure_ascii=False, indent=2)

        todo: List[dict] = []
        for ln in lines:
            done = timeline.get(ln["id"])
            if not opts.force and done and done.get("text") == ln["text"] and os.path.exists(done.get("file", "")):
                continue
            if only and ln["id"] not in only:
                continue
            todo.append(ln)
        print(f"作品：{work}｜{voice_note}｜模型 {model}｜共 {len(lines)} 句，待生成 {len(todo)} 句｜"
              f"句内停顿上限 {max_pause:g} 秒｜目标语速 "
              + (f"{target_rate:g} 字/秒（最多提速 {max_tempo:g} 倍）" if target_rate else "不调整"))

        def job(ln: dict) -> Tuple[dict, Optional[str]]:
            path = os.path.join(audio_dir, f"台词{ln['id']:02d}.wav")
            try:
                data = synthesize(ln["text"], voice, style, model, cfg, api_key)
                with open(path, "wb") as f:
                    f.write(data)
                if probe(path)["duration"] <= 0:
                    raise SpecError("生成的音频无法解码")
                duration, tempo = tidy_speech(path, max_pause, target_rate,
                                              visible_len(ln["text"]), max_tempo)
                if duration <= 0:
                    raise SpecError("整理后没有声音了")
                return ln, None
            except SpecError as e:
                return ln, str(e)

        failed: List[str] = []
        if todo:
            with ThreadPoolExecutor(max_workers=max(1, opts.workers)) as pool:
                for ln, err in pool.map(job, todo):
                    if err:
                        failed.append(f"第 {ln['id']} 句「{ln['text']}」：{err}")
                        print(f"  ✗ {ln['id']:2d} {ln['text']}  {err}")
                        continue
                    dur = probe(os.path.join(audio_dir, f"台词{ln['id']:02d}.wav"))["duration"]
                    timeline[ln["id"]] = {
                        "id": ln["id"], "text": ln["text"],
                        "file": os.path.join(audio_dir, f"台词{ln['id']:02d}.wav"),
                        "duration": round(dur, 3), "tidy": TIDY_VERSION}
                    rate = visible_len(ln["text"]) / dur if dur else 0.0
                    print(f"  ✓ {ln['id']:2d} {dur:5.2f}s  {rate:.1f} 字/秒  {ln['text']}")
                    with open(timeline_path, "w", encoding="utf-8") as f:  # 每句落盘，中断不丢
                        json.dump(sorted(timeline.values(), key=lambda x: x["id"]), f,
                                  ensure_ascii=False, indent=2)

        missing = [ln["id"] for ln in lines if ln["id"] not in timeline]
        total = sum(v["duration"] for v in timeline.values())
        print(f"\n配音目录：{audio_dir}")
        print(f"时间线：{timeline_path}（{len(timeline)} 句，共 {total:.1f} 秒）")
        if missing:
            print(f"还没生成的句子：{missing}")
            return 2
        print("下一步：重新运行 plan_stock_video.py（时间线改用真实时长），再运行 render_stock_video.py。")
        return 0
    except (SpecError, OSError, json.JSONDecodeError, subprocess.SubprocessError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
