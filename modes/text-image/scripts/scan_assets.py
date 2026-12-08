#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描素材，重写 registry.json 与 ASSETS.md。

扫描范围：
    - 背景音乐：技能根目录 `bgm/`（技能级共享，各 Mode 均可取用）
    - 字体、参考截图：modes/text-image/assets/{font,pic}/（text-image 专属）

清单里的 `path` 一律相对技能根目录（deep-video-director/）。

用法：
    python3 modes/text-image/scripts/scan_assets.py

选素材时只读这两份清单，不直接列目录。
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from typing import Dict, List

from PIL import Image, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL_ROOT = os.path.dirname(os.path.dirname(MODE_DIR))
ASSETS = os.path.join(MODE_DIR, "assets")
BGM_DIR = os.path.join(SKILL_ROOT, "bgm")

BGM_EXT = (".mp3", ".m4a", ".wav", ".aac", ".flac")
FONT_EXT = (".ttf", ".otf", ".ttc")
PIC_EXT = (".png", ".jpg", ".jpeg", ".webp")
BT = chr(96)


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def audio_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True,
    )
    try:
        return round(float(out.stdout.strip()), 2)
    except ValueError:
        return 0.0


def font_family(path: str) -> str:
    try:
        return " / ".join(str(x) for x in ImageFont.truetype(path, 40, index=0).getname())
    except Exception:
        return "（无法读取）"


def font_role(name: str, aliases: Dict[str, List[str]]) -> str:
    low = name.lower()
    for role, keys in aliases.items():
        if any(k.lower() in low for k in keys):
            return role
    return "未归类"


def scan() -> dict:
    with open(os.path.join(MODE_DIR, "layouts", "layouts.json"), "r", encoding="utf-8") as f:
        fonts_cfg = json.load(f)["fonts"]
    aliases = fonts_cfg["user_alias"]

    # 字体有两个来源：技能根共享目录（各 Mode 共享，优先）与本 Mode 专属目录。
    # 共享目录里的字体在所有 Mode 渲染结果一致，不会出现「两份拷贝各自漂移」。
    font_dirs = []
    if fonts_cfg.get("shared_dir"):
        font_dirs.append((os.path.join(SKILL_ROOT, fonts_cfg["shared_dir"]),
                          "共享（技能根 font/）"))
    font_dirs.append((os.path.join(ASSETS, "font"), "本 Mode 专属"))

    reg: Dict[str, List[dict]] = {"bgm": [], "font": [], "pic": []}
    for kind, exts in (("bgm", BGM_EXT), ("font", FONT_EXT), ("pic", PIC_EXT)):
        if kind == "font":
            roots = font_dirs
        else:
            roots = [(BGM_DIR if kind == "bgm" else os.path.join(ASSETS, kind), "")]
        for d, base_group in roots:
            os.makedirs(d, exist_ok=True)
            # 递归子目录:bgm/ 下按风格分了多个曲库(如「中国风纯音乐---386首」),
            # 非递归会让整库进不了清单,选曲时根本看不见。
            for root, dirs, files in os.walk(d):
                dirs.sort()
                group = os.path.relpath(root, d)
                group = "" if group == "." else group
                if base_group:
                    group = base_group if not group else base_group + "/" + group
                for name in sorted(files):
                    if not name.lower().endswith(exts):
                        continue
                    path = os.path.join(root, name)
                    item = {
                        "name": name,
                        "path": os.path.relpath(path, SKILL_ROOT),
                        "bytes": os.path.getsize(path),
                        "sha256": sha256(path),
                    }
                    if group:
                        item["group"] = group
                    if kind == "bgm":
                        item["duration"] = audio_duration(path)
                    elif kind == "font":
                        item["family"] = font_family(path)
                        item["role"] = font_role(name, aliases)
                    else:
                        with Image.open(path) as im:
                            item["width"], item["height"] = im.size
                    reg[kind].append(item)
    return reg


def write_markdown(reg: dict, path: str) -> None:
    out = [
        "# 资产总账（text-image）",
        "",
        "> 本文件由 " + BT + "scripts/scan_assets.py" + BT + " 生成，**不要手改**。新增或删除素材后重新运行该脚本。",
        "> 选 BGM、字体或参考图时只读本清单与 " + BT + "registry.json" + BT + "，不直接列目录。",
        "> 清单里的 " + BT + "path" + BT + " 一律相对技能根目录（deep-video-director/）。",
        "",
    ]
    titles = {
        "bgm": ("背景音乐 " + BT + "bgm/" + BT + "（技能根目录，各 Mode 共享）", ["时长", "大小"]),
        "font": ("字体 " + BT + "font/" + BT + "（技能根目录，各 Mode 共享）与 " + BT + "modes/text-image/assets/font/" + BT + "（本 Mode 专属）", ["字体族", "归类", "大小"]),
        "pic": ("参考截图 " + BT + "modes/text-image/assets/pic/" + BT, ["尺寸", "大小"]),
    }
    for kind in ("bgm", "font", "pic"):
        title, cols = titles[kind]
        out.append("## " + title)
        out.append("")
        items = reg[kind]
        if not items:
            out.append("（空）")
            out.append("")
            continue
        head = ["文件"] + cols + ["sha256 前 12 位"]
        groups = []
        for it in items:
            g = it.get("group", "")
            if not any(x[0] == g for x in groups):
                groups.append((g, []))
            for gi, (gg, lst) in enumerate(groups):
                if gg == g:
                    groups[gi][1].append(it)
        for g, lst in groups:
            if kind == "bgm" and g:
                out.append("### 曲库：" + g + "（%d 首）" % len(lst))
                out.append("")
            elif kind == "font" and g:
                out.append("#### " + g)
                out.append("")
            out.append("| " + " | ".join(head) + " |")
            out.append("|" + "|".join(["---"] * len(head)) + "|")
            for it in lst:
                row = [BT + it["name"] + BT]
                if kind == "bgm":
                    row += ["%ss" % it["duration"], "%d KB" % (it["bytes"] / 1024)]
                elif kind == "font":
                    row += [it["family"], it["role"], "%d KB" % (it["bytes"] / 1024)]
                else:
                    row += ["%dx%d" % (it["width"], it["height"]), "%d KB" % (it["bytes"] / 1024)]
                row.append(it["sha256"][:12])
                out.append("| " + " | ".join(row) + " |")
            out.append("")
    out += [
        "## 规则",
        "",
        "- 字体放在技能根目录 " + BT + "font/" + BT + "（各 Mode 共享，与 " + BT + "bgm/" + BT + " 同级）：同一份字体在所有 Mode 渲染一致；本 Mode 专属字体放 " + BT + "modes/text-image/assets/font/" + BT + "，共享目录优先。",
        "- 字体归类：文件名含 " + BT + "serif/song/宋" + BT + " 归衬线，含 " + BT + "sans/hei/黑" + BT + " 归黑体；" + BT + "未归类" + BT + " 的字体不会被自动使用，需要改名或改 " + BT + "layouts.json" + BT + " 的 " + BT + "fonts.user_alias" + BT + "。",
        "- " + BT + "modes/text-image/assets/pic/" + BT + " 只放布局参考截图，不作为背景素材来源。",
        "- 背景音乐放在技能根目录 " + BT + "bgm/" + BT + "（与 " + BT + "voices/" + BT + " 同级，技能级共享，各 Mode 均可取用）：用户自备文件放入该目录；或经 mcode-tools 连接器生成（connector__matrix__batch_text_to_music，纯音乐省略 lyrics），生成后下载登记到该目录。",
        "- " + BT + "bgm/" + BT + " 下按风格分了多个曲库（子目录），清单里按曲库分组列出；选曲先看曲库名再挑具体曲目。",
        "- " + BT + "bgm/" + BT + " 是本机本地库（被 " + BT + ".gitignore" + BT + " 排除，不随仓库分发）；克隆仓库后需自备背景音乐，下表的 " + BT + "bgm/" + BT + " 条目只对本机有效。",
        "",
    ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


def main() -> int:
    reg = scan()
    reg_path = os.path.join(ASSETS, "registry.json")
    md_path = os.path.join(ASSETS, "ASSETS.md")
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    write_markdown(reg, md_path)
    print("bgm %d · font %d · pic %d" % (len(reg["bgm"]), len(reg["font"]), len(reg["pic"])))
    print("已写入 " + reg_path)
    print("已写入 " + md_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
