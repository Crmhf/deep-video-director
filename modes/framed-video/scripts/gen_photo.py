#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成解说时要插进去的照片（MiniMax 文生图）。

方案二（H2 文字解说）里，解说那一段可以把定住的画面换成一张照片。
照片用 MiniMax-H3-Image 现生成，提示词规则见 references/keyframe-generation-guide.md：
比例只靠 size 参数控制，提示词里不写「9:16 竖屏」这类词，并明确「纯画面无边框」。

用法：
    python3 gen_photo.py --prompt "中国风水墨画风格，一位老者在山谷茅屋前抚卷" \\
        --out <照片.png> [--size 1024x768]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
KEY_FILE = os.path.join(SKILL, "ak", "key.md")
BASE_URL = "https://api.minimax.cn/v1"
MODEL = "MiniMax-H3-Image"


def load_key() -> str:
    try:
        text = open(KEY_FILE, "r", encoding="utf-8").read()
    except OSError:
        return ""
    m = re.search(r"^\s*[-*]\s*image\.apiKey\s*[:=]\s*(\S+)", text, re.M)
    return m.group(1) if m else ""


def generate(prompt: str, size: str, out_path: str, model: str = MODEL) -> str:
    api_key = load_key()
    if not api_key:
        raise SystemExit("错误：缺少 image.apiKey（在 ak/key.md 加一行 `- image.apiKey: <Key>`）")
    body = {"model": model, "prompt": prompt, "n": 1, "size": size}
    req = urllib.request.Request(
        BASE_URL + "/images/generations", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"错误：图片服务返回 HTTP {e.code}："
                         f"{e.read().decode('utf-8', 'replace')[:400]}")
    url = (data.get("data") or [{}])[0].get("url")
    if not url:
        raise SystemExit(f"错误：图片服务没返回 URL：{json.dumps(data, ensure_ascii=False)[:300]}")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as r:
        blob = r.read()
    with open(out_path, "wb") as f:
        f.write(blob)
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description="生成解说插入用的照片")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1024x768", help="宽x高（面积须在 655360–20000000 之间）")
    ap.add_argument("--model", default=MODEL)
    opts = ap.parse_args()
    path = generate(opts.prompt, opts.size, opts.out, opts.model)
    print(f"✓ {path}  {os.path.getsize(path) / 1e3:.0f}KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
