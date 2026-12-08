#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""素材获取：按场景搜索、过滤、下载到 mp4/down/<场景>/，并维护素材索引 index.json。

思路来自 MoneyPrinterTurbo 的 app/services/material.py：按搜索词逐个查、按最短时长过滤、
挑合适的分辨率、按来源去重、下载后校验可解码、凑够需要的数量就停。在此基础上加了四件事：
按场景分目录、素材索引、免凭证的 Coverr。默认不做任何人物过滤；需要时可用
--people asian / none 开启（按标题人物词 + 封面视觉复核），会明显变慢。

用法（在技能根目录执行）：
    # 按场景批量取材（推荐）：scenes.json 描述每个场景的搜索词与需求
    python3 modes/stock-footage-video/scripts/fetch_materials.py --scenes <作品>/temp/scenes.json

    # 单个场景
    python3 modes/stock-footage-video/scripts/fetch_materials.py \
        --scene 城市夜景 --terms "city night,night traffic" --need 3

    # 只看候选、不下载
    python3 modes/stock-footage-video/scripts/fetch_materials.py --scene 雪山 --terms snow --dry-run

    # 按已知的链接或 Coverr ID 直接下载（例如在浏览器里挑好）
    python3 modes/stock-footage-video/scripts/fetch_materials.py --scene 雪山 \
        --urls "coverr:TV8wU3ruAA,https://cdn.coverr.co/videos/xxx/1080p.mp4"

    # 登记手工放进 mp4/down/<场景>/ 的素材
    python3 modes/stock-footage-video/scripts/fetch_materials.py --scan

scenes.json 的格式：
    [{"scene": "城市夜景", "terms": ["city night", "night traffic"], "need": 3,
      "people": "none", "orientation": "portrait", "provider": "coverr"}]
其中只有 scene 与 terms 必填；其余不写就用命令行参数的值。

凭证（都不配也能用 Coverr）：
    Pexels    ak/key.md 里 `- pexels.apiKey: <Key>`（https://www.pexels.com/api/account/ ）
    Pixabay   `- pixabay.apiKey: <Key>`（https://pixabay.com/api/docs/ ）
    Unsplash  `- unsplash.accessKey: <Key>`（https://unsplash.com/developers ，只有照片）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _sf_common import (  # noqa: E402
    MATERIAL_DIR,
    SpecError,
    load_material_index,
    probe,
    safe_name,
    save_material_index,
    sha256_file,
)
from material_sources import (  # noqa: E402
    BROWSER_UA,
    Candidate,
    Http,
    PROVIDER_NOTE,
    VisionChecker,
    get_coverr,
    judge_people,
    load_cookie_header,
    missing_key_hint,
    provider_available,
    provider_keys,
    run_search,
)

RATIO_ORIENTATION = {"9:16": "portrait", "3:4": "portrait", "2:3": "portrait",
                     "16:9": "landscape", "4:3": "landscape", "1:1": "any"}
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="按场景搜索并下载素材到 mp4/down/<场景>/")
    ap.add_argument("--scenes", help="场景清单 JSON（格式见文件头）")
    ap.add_argument("--scene", help="单个场景名（用作子目录名，可中文）")
    ap.add_argument("--terms", help="英文搜索词，逗号分隔；单个场景时必填")
    ap.add_argument("--need", type=int, default=3, help="每个场景要几条素材，默认 3")
    ap.add_argument("--urls", help="直接下载：媒体直链或 coverr:<id>，逗号分隔（配合 --scene）")
    ap.add_argument("--scan", action="store_true", help="只登记 mp4/down/ 下已有的素材")
    ap.add_argument("--provider", default="auto",
                    help="素材源，逗号分隔表示依次尝试；auto = coverr → pexels → pixabay")
    ap.add_argument("--ratio", default="9:16", help="成片比例，用来决定默认画幅偏好")
    ap.add_argument("--orientation", choices=["portrait", "landscape", "any"],
                    help="画幅偏好；不写则按 --ratio 推")
    ap.add_argument("--strict-orientation", action="store_true", help="画幅不符的直接排除")
    ap.add_argument("--people", choices=["any", "asian", "none"], default="any",
                    help="人物策略（可选）：默认 any 不过滤；asian=只要无人或亚洲面孔；none=不能有人")
    ap.add_argument("--vision", choices=["auto", "on", "off"], default="auto",
                    help="封面视觉复核，只在 --people 不是 any 时生效：auto=配置了视觉模型就开")
    ap.add_argument("--min-duration", type=float, default=5.0)
    ap.add_argument("--max-duration", type=float, default=0.0, help="0 表示不限")
    ap.add_argument("--min-long-side", type=int, default=720, help="下载后长边低于此值就丢弃")
    ap.add_argument("--max-pages", type=int, default=3, help="每个搜索词最多翻几页")
    ap.add_argument("--page-size", type=int, default=50)
    ap.add_argument("--sort", default="", help="排序：留空=相关度；coverr 可用 newest")
    ap.add_argument("--include-premium", action="store_true", help="默认只取免费素材")
    ap.add_argument("--no-ai", action="store_true", help="排除 AI 生成的素材")
    ap.add_argument("--dry-run", action="store_true", help="只列候选，不下载")
    ap.add_argument("--out-root", default=MATERIAL_DIR)
    ap.add_argument("--sleep", type=float, default=0.5, help="两次搜索请求之间的间隔秒数")
    ap.add_argument("--proxy", help="HTTP 代理（Pexels Cookie 模式需要与浏览器同出口）")
    ap.add_argument("--user-agent", help="浏览器 UA（Pexels Cookie 模式需要与浏览器一致）")
    return ap.parse_args(argv)


def load_scenes(opts: argparse.Namespace) -> List[dict]:
    """把 --scenes / --scene 统一成场景清单，并补上命令行默认值。"""
    scenes: List[dict] = []
    if opts.scenes:
        with open(opts.scenes, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):  # 也接受 {"scenes": [...]} 的写法
            data = data.get("scenes", [])
        for item in data:
            if not item.get("scene") or not item.get("terms"):
                raise SpecError(f"scenes.json 里每个场景都要有 scene 与 terms：{item}")
            scenes.append(dict(item))
    elif opts.scene and (opts.terms or opts.urls):
        scenes.append({"scene": opts.scene,
                       "terms": [t.strip() for t in (opts.terms or "").split(",") if t.strip()]})
    elif not opts.scan:
        raise SpecError(
            "需要 --scenes <file.json>，或 --scene <名称> 加 --terms / --urls；登记已有素材用 --scan")
    orientation = opts.orientation or RATIO_ORIENTATION.get(opts.ratio, "portrait")
    for s in scenes:
        s.setdefault("need", opts.need)
        s.setdefault("people", opts.people)
        s.setdefault("orientation", orientation)
        s.setdefault("provider", opts.provider)
        s["terms"] = [t.strip() for t in (s.get("terms") or []) if t and t.strip()]
    return scenes


def resolve_providers(name: str, keys: Dict[str, str]) -> List[str]:
    """把 provider 取值展开成实际可用的列表；一个都不可用时说明缺什么。"""
    names = ["coverr", "pexels", "pixabay"] if name.strip().lower() == "auto" else [
        n.strip().lower() for n in name.split(",") if n.strip()]
    bad = [n for n in names if n not in PROVIDER_NOTE]
    if bad:
        raise SpecError(f"未知素材源 {bad}，可选：{', '.join(PROVIDER_NOTE)}")
    ready = [n for n in names if provider_available(n, keys)]
    if not ready:
        raise SpecError("没有可用的素材源，缺凭证：\n" + "\n".join(
            f"  {n}：{missing_key_hint(n)}" for n in names) + "\nCoverr 不需要凭证，可用 --provider coverr。")
    return ready


# ---------------------------------------------------------------- 筛选

def basic_reject(cand: Candidate, s: dict, opts: argparse.Namespace) -> str:
    """与「人」无关的硬性规则；返回排除原因，空串表示通过。"""
    if cand.premium and not opts.include_premium:
        return "付费素材"
    if cand.kind == "video" and cand.duration and cand.duration < opts.min_duration:
        return f"时长不足 {opts.min_duration:g}s"
    if opts.max_duration and cand.duration > opts.max_duration:
        return f"时长超过 {opts.max_duration:g}s"
    if opts.no_ai and cand.ai:
        return "AI 生成"
    if opts.strict_orientation and cand.vertical is not None:
        if s["orientation"] == "portrait" and not cand.vertical:
            return "要求竖屏"
        if s["orientation"] == "landscape" and cand.vertical:
            return "要求横屏"
    return ""


def rank_key(cand: Candidate, orientation: str) -> tuple:
    """画幅匹配 > 标题无人物词 > 更热门 > 时长接近 10 秒。"""
    same = cand.vertical is not None and (
        (orientation == "portrait" and cand.vertical) or (orientation == "landscape" and not cand.vertical))
    return (0 if same else 1, 1 if cand.meta_people else 0, -cand.downloads, abs(cand.duration - 10.0))


def collect(s: dict, opts: argparse.Namespace, providers: List[str], keys: Dict[str, str],
            http: Http, vision: VisionChecker, cache: Dict[str, dict]
            ) -> Tuple[List[Candidate], List[Tuple[Candidate, str]]]:
    """逐个素材源、逐个搜索词收集候选；通过的有 need×4 条就停。返回（通过, 排除及原因）。"""
    want = int(s["need"]) * 4
    kept: List[Candidate] = []
    dropped: List[Tuple[Candidate, str]] = []
    seen = set()
    for provider in providers:
        if len(kept) >= want:
            break
        for term in s["terms"]:
            if len(kept) >= want:
                break
            for page in range(1, opts.max_pages + 1):
                cands, total = run_search(provider, http, term, page, opts.page_size,
                                          s["orientation"], keys, opts.sort)
                fresh = [c for c in cands if (c.provider, c.id) not in seen]
                seen.update((c.provider, c.id) for c in fresh)
                for c in fresh:
                    reason = basic_reject(c, s, opts) or judge_people(c, s["people"], vision, cache)
                    if reason:
                        dropped.append((c, reason))
                    else:
                        kept.append(c)
                if not fresh or page * opts.page_size >= total or len(kept) >= want:
                    break
                time.sleep(opts.sleep)
    kept.sort(key=lambda c: rank_key(c, s["orientation"]))
    return kept, dropped


def people_label(cand: Candidate) -> str:
    """索引里的人物标注：默认不过滤时是「未检查」；开了过滤才写复核结论。"""
    info = cand.vision or {}
    if not info:
        return "标题含人物词" if cand.meta_people else "未检查"
    if info.get("people") == "none":
        return "无人"
    return f"有人·{info.get('region', '未知')}"


# ---------------------------------------------------------------- 下载与索引

def dest_of(cand: Candidate, scene: str, out_root: str) -> str:
    ext = ".jpg" if cand.kind == "image" else ".mp4"
    name = f"{cand.provider}-{safe_name(cand.id, 24)}-{safe_name(cand.title or cand.id, 40)}{ext}"
    return os.path.join(out_root, safe_name(scene), name)


def save_candidate(cand: Candidate, scene: str, terms: List[str], out_root: str,
                   http: Http, opts: argparse.Namespace) -> Tuple[str, dict]:
    """下载（已存在则跳过）、用 ffprobe 复核分辨率，返回（相对 out_root 的路径, 索引项）。"""
    dest = dest_of(cand, scene, out_root)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if not os.path.exists(dest):
        http.download(cand.url, dest)
    info = probe(dest)
    if cand.kind == "video":
        if info["duration"] <= 0:
            os.remove(dest)
            raise SpecError("下载后无法解码，已删除")
        if max(info["width"], info["height"]) < opts.min_long_side:
            os.remove(dest)
            raise SpecError(f"实际分辨率 {info['width']}x{info['height']}，长边不足 {opts.min_long_side}，已删除")
    entry = {
        "provider": cand.provider, "kind": cand.kind, "id": cand.id, "scenes": [scene],
        "title": cand.title, "tags": cand.tags, "duration": round(info["duration"], 3),
        "width": info["width"], "height": info["height"],
        "vertical": (info["height"] > info["width"]) if info["width"] and info["height"] else None,
        "people": people_label(cand),
        "people_check": "vision" if cand.vision else ("metadata" if cand.meta_people else "none"),
        "premium": cand.premium, "ai_generated": cand.ai,
        "source_url": cand.url, "page_url": cand.page, "terms": terms,
        "sha256": sha256_file(dest), "bytes": os.path.getsize(dest),
        "added": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return os.path.relpath(dest, out_root), entry


def find_existing(index: dict, cand: Candidate) -> Optional[str]:
    for rel, v in index["items"].items():
        if v.get("provider") == cand.provider and str(v.get("id")) == cand.id:
            return rel
    return None


def link_scene(index: dict, rel: str, entry: dict, scene: str) -> None:
    """同一条素材被多个场景用到时只存一份，索引里把场景名追加进去。"""
    old = index["items"].get(rel)
    if old:
        if scene not in old.setdefault("scenes", []):
            old["scenes"].append(scene)
    else:
        index["items"][rel] = entry


def process_scene(s: dict, opts: argparse.Namespace, providers: List[str], keys: Dict[str, str],
                  http: Http, vision: VisionChecker, cache: Dict[str, dict], index: dict) -> int:
    print(f"\n场景「{s['scene']}」 需要 {s['need']} 条 · 搜索词 {s['terms']} · 人物策略 {s['people']}")
    kept, dropped = collect(s, opts, providers, keys, http, vision, cache)
    if dropped:
        print("  排除：" + "，".join(f"{k} ×{v}" for k, v in Counter(r for _, r in dropped).most_common()))
    if opts.dry_run:
        for c, r in dropped[:14]:
            print(f"  ✗ {c.provider}:{c.id} {c.duration:5.1f}s  {c.title[:38]}  ← {r}")
    if not kept:
        print("  ✗ 没有通过筛选的候选。换更通用的英文搜索词（forest / city / ocean 这类），"
              "或加 --max-pages、放宽 --people。")
        return 0
    saved = 0
    for cand in kept:
        if saved >= int(s["need"]):
            break
        head = f"{cand.provider}:{cand.id}  {cand.duration:5.1f}s  {people_label(cand)}  {cand.title[:34]}"
        if opts.dry_run:
            print(f"  ✓ {head}")
            saved += 1
            continue
        try:
            rel = find_existing(index, cand)
            if rel:
                link_scene(index, rel, index["items"][rel], s["scene"])
                print(f"  ↻ 已在素材库，复用  {head}")
            else:
                rel, entry = save_candidate(cand, s["scene"], s["terms"], opts.out_root, http, opts)
                link_scene(index, rel, entry, s["scene"])
                print(f"  ✓ {rel}  ({entry['width']}x{entry['height']}, {entry['duration']}s)")
            saved += 1
        except SpecError as e:
            print(f"  ✗ {head}\n      {e}")
    if not opts.dry_run:
        save_material_index(index, opts.out_root)
        print(f"  → {os.path.join(opts.out_root, safe_name(s['scene']))}")
    return saved


def download_urls(opts: argparse.Namespace, index: dict, http: Http) -> int:
    """--urls：媒体直链或 coverr:<id>，直接下载进 --scene 目录。"""
    scene = opts.scene or "未分类"
    saved = 0
    for raw in [u.strip() for u in opts.urls.split(",") if u.strip()]:
        low = raw.lower()
        ext = low.rsplit(".", 1)[-1] if "." in low.rsplit("/", 1)[-1] else ""
        if low.startswith("coverr:"):
            cand = get_coverr(http, raw.split(":", 1)[1])
            if not cand:
                print(f"  ✗ Coverr 上找不到 {raw}")
                continue
        elif low.startswith("http") and ext in ("mp4", "mov") + IMAGE_EXTS:
            cand = Candidate(provider="direct", cid=raw.split("/")[-1].rsplit(".", 1)[0][:24],
                             url=raw, kind="image" if ext in IMAGE_EXTS else "video", page=raw)
        else:
            print(f"  ✗ 不支持的链接（只支持媒体直链或 coverr:<id>）：{raw}")
            continue
        try:
            rel, entry = save_candidate(cand, scene, [], opts.out_root, http, opts)
            link_scene(index, rel, entry, scene)
            saved += 1
            print(f"  ✓ {rel}  ({entry['width']}x{entry['height']}, {entry['duration']}s)")
        except SpecError as e:
            print(f"  ✗ {raw[:70]}\n      {e}")
    save_material_index(index, opts.out_root)
    return saved


def scan_existing(opts: argparse.Namespace, index: dict) -> int:
    """登记 out-root/<场景>/ 下的媒体文件，并清掉文件已不存在的索引项。"""
    n = 0
    if os.path.isdir(opts.out_root):
        for scene in sorted(os.listdir(opts.out_root)):
            scene_dir = os.path.join(opts.out_root, scene)
            if not os.path.isdir(scene_dir):
                continue
            for name in sorted(os.listdir(scene_dir)):
                path = os.path.join(scene_dir, name)
                rel = os.path.relpath(path, opts.out_root)
                is_img = name.lower().endswith(IMAGE_EXTS)
                if name.startswith(".") or rel in index["items"] or not (
                        is_img or name.lower().endswith((".mp4", ".mov"))):
                    continue
                info = probe(path)
                index["items"][rel] = {
                    "provider": "local", "kind": "image" if is_img else "video",
                    "id": os.path.splitext(name)[0], "scenes": [scene], "title": "", "tags": [],
                    "duration": round(info["duration"], 3), "width": info["width"], "height": info["height"],
                    "vertical": (info["height"] > info["width"]) if info["width"] and info["height"] else None,
                    "people": "未知", "people_check": "none", "page_url": "", "source_url": "",
                    "terms": [], "added": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                n += 1
    gone = [rel for rel in index["items"] if not os.path.exists(os.path.join(opts.out_root, rel))]
    for rel in gone:
        del index["items"][rel]
    save_material_index(index, opts.out_root)
    print(f"登记 {n} 条，清理 {len(gone)} 条失效记录 → {os.path.join(opts.out_root, 'index.json')}")
    return n


def main(argv: Optional[List[str]] = None) -> int:
    opts = parse_args(argv)
    try:
        keys = provider_keys()
        http = Http(ua=opts.user_agent or keys["pexels_ua"] or BROWSER_UA,
                    proxy=opts.proxy or keys["pexels_proxy"] or None,
                    cookie=load_cookie_header() if "pexels-web" in opts.provider else None)
        index = load_material_index(opts.out_root)
        if opts.scan:
            scan_existing(opts, index)
            return 0
        if opts.urls:
            return 0 if download_urls(opts, index, http) else 2
        scenes = load_scenes(opts)
        # 默认不过滤人物（--people any）：不做任何人物判断，也不调用视觉模型
        vision = VisionChecker(enabled=opts.people != "any" and opts.vision in ("auto", "on"), http=http)
        print(f"素材源：{' → '.join(resolve_providers(opts.provider, keys))}｜"
              f"视觉复核：{'开' if vision.enabled else '关'}｜落点：{opts.out_root}")
        cache: Dict[str, dict] = {}
        total = 0
        for s in scenes:
            total += process_scene(s, opts, resolve_providers(s["provider"], keys), keys,
                                   http, vision, cache, index)
        if opts.dry_run:
            print("\n（dry-run：未下载。去掉 --dry-run 正式取材。）")
            return 0
        unused = [n for n in ("pexels", "pixabay", "unsplash") if not provider_available(n, keys)]
        if unused:
            print("\n提示：以下素材源还没配 Key，配上后可选范围更大（Coverr 横屏为主、亚洲题材少）：")
            for n in unused:
                print(f"  {n}：{missing_key_hint(n)}")
        print(f"\n完成：共 {total} 条可用，索引 {os.path.join(opts.out_root, 'index.json')}")
        return 0 if total else 2
    except SpecError as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
