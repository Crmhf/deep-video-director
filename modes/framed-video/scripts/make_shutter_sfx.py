#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成「拍照」快门音效（相机快门声）。

技能库里没有现成的快门音效，参考片 21.mp4 里也不含快门（已实测：宽带瞬态检测
只命中语音的爆破音，没有独立于语音的快门点击）。所以这里合成一份，两声快门
（反光镜抬起 + 落下），带金属余韵。

产物：assets/sfx/相机快门.wav（48kHz 单声道 16bit）

用法：
    python3 make_shutter_sfx.py [输出路径]
"""
import os
import sys

import numpy as np

SR = 48000


def _burst(rng, dur, decay, tone):
    """一次咔哒声：宽带噪声 + 金属谐振，指数衰减。"""
    n = int(SR * dur)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n) * np.exp(-t / decay)
    sig = noise
    for f, a, d in tone:
        sig += a * np.sin(2 * np.pi * f * t) * np.exp(-t / d)
    return sig


def build() -> np.ndarray:
    rng = np.random.default_rng(20261207)
    total = 0.42
    out = np.zeros(int(SR * total), dtype=np.float64)

    # 第一声：反光镜抬起（轻、闷）
    c1 = _burst(rng, 0.16, 0.010, [(1900, 0.55, 0.030), (3400, 0.30, 0.020),
                                   (620, 0.35, 0.045)])
    # 第二声：快门落下（重、脆）
    c2 = _burst(rng, 0.26, 0.013, [(1500, 0.70, 0.045), (2750, 0.45, 0.030),
                                   (4300, 0.25, 0.018), (430, 0.40, 0.060)])

    out[:len(c1)] += c1 * 0.72
    s2 = int(SR * 0.072)
    out[s2:s2 + len(c2)] += c2

    # 一点房间混响尾巴，让它像在现场拍而不是贴片
    tail = np.zeros(len(out))
    for delay_ms, gain in ((18, 0.30), (31, 0.18), (47, 0.10)):
        d = int(SR * delay_ms / 1000)
        tail[d:] += out[:len(out) - d] * gain
    out += tail * 0.30

    # 高频轻提一点，听感更脆
    prev = np.copy(out)
    for i in range(1, len(out)):
        out[i] = 0.86 * out[i] + 0.14 * prev[i]

    peak = np.max(np.abs(out))
    if peak > 0:
        out = out / peak * 0.92
    # 头尾淡入淡出，避免咔哒爆音
    ramp = int(SR * 0.002)
    out[:ramp] *= np.linspace(0, 1, ramp)
    out[-ramp:] *= np.linspace(1, 0, ramp)
    return out


def write_wav(path: str, sig: np.ndarray) -> None:
    import wave
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    pcm = np.clip(sig, -1.0, 1.0)
    pcm = (pcm * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def main() -> int:
    default = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "assets", "sfx", "相机快门.wav")
    out = sys.argv[1] if len(sys.argv) > 1 else default
    write_wav(out, build())
    print(f"✓ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
