#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""素材源适配：把 Coverr / Pexels / Pixabay / Unsplash 的搜索结果统一成同一种候选，
并做「尽量不出现外国人」的过滤。被 fetch_materials.py 使用，不单独执行。

各来源的搜索规则（2026-12 实测）：
- coverr   公开接口 coverr.co/papi/videos，不需要任何凭证；query + page + page_size(≤100)，
           sort=newest 可用；竖屏/付费/时长等筛选参数会被忽略，只能取回后本地过滤。
- pexels   官方 API，需要 pexels.apiKey；支持 orientation 筛选；返回里没有标题，只能从
           页面地址的 slug 推断标签。
- pixabay  官方 API，需要 pixabay.apiKey；返回自带 tags。
- unsplash 官方 API，需要 unsplash.accessKey；只有照片。
搜索词一律用英文短词（MoneyPrinterTurbo 的规则：1–3 个单词、带主主体）。
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from _sf_common import (  # noqa: E402
    PEXELS_COOKIE_PATH,
    SpecError,
    load_keys,
    service_endpoints,
)

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)
COVERR_API = "https://coverr.co/papi"
PEXELS_API = "https://api.pexels.com/videos"
PEXELS_WEB_API = "https://www.pexels.com/en-us/api/v3/search/videos"
PIXABAY_API = "https://pixabay.com/api/videos/"
UNSPLASH_API = "https://api.unsplash.com"

PROVIDER_NOTE = {
    "coverr": "免凭证；横屏为主、亚洲题材少",
    "pexels": "需 pexels.apiKey；支持竖屏筛选",
    "pexels-web": "需 ak/pexels-cookie.txt，且出口 IP/UA 必须与导出 Cookie 的浏览器一致",
    "pixabay": "需 pixabay.apiKey；自带标签",
    "unsplash": "需 unsplash.accessKey；只有照片",
}

VISION_PROMPT = (
    "看这张视频封面图，只输出 JSON："
    '{"people": none|few|many, "region": asian|western|african|unknown|none, "note": "一句话"}。'
    "region 判断画面中人物的外貌更像哪个地区；没有人物则为 none。"
)

# 标题 / 标签里出现这些词，说明画面里大概率有人
PEOPLE_EXACT = {
    "woman", "women", "man", "men", "person", "people", "human", "girl", "girls", "boy", "boys",
    "lady", "ladies", "guy", "guys", "kid", "kids", "child", "children", "baby", "babies",
    "toddler", "teenager", "model", "models", "portrait", "portraits", "selfie", "face",
    "couple", "couples", "friends", "crowd", "family", "mother", "father", "bride", "groom",
    "worker", "monk", "monks", "nun", "nuns", "eskimo", "tribe", "villager", "villagers",
    "santa", "chef", "barista", "doctor", "nurse", "patient", "businessman", "businesswoman",
    "salesman", "spokesman", "cameraman", "gentleman", "gentlemen", "cowboy", "cowboys",
    "fishermen", "farmer", "farmers", "driver", "drivers", "tourist", "tourists", "hiker",
    "hikers", "passenger", "passengers", "pedestrian", "pedestrians",
}
PEOPLE_SUFFIXES = ("woman", "man", "men", "girl", "boy", "kid", "child", "person", "people",
                   "lady", "guy", "couple", "friend", "family", "farmer", "tourist", "hiker",
                   "driver", "worker", "customer", "player", "swimmer", "surfer", "climber")
PEOPLE_EXCEPTIONS = {
    "human", "humans", "german", "germans", "germany", "roman", "romans", "romania", "oman",
    "superman", "batman", "spiderman", "snowman", "sandman", "pacman", "talisman", "handy",
    "specimen", "specimens", "abdomen", "stamen", "lumen", "omen", "semen", "regimen",
    "kidney", "kidneys", "childhood", "ladybug", "ladybugs", "surface", "interface", "typeface",
}
PEOPLE_ZH = ("女", "男", "人物", "人们", "行人", "客人", "老人", "孩子", "儿童", "婴儿", "模特",
             "肖像", "自拍", "情侣", "夫妻", "一家", "家庭", "父母", "游客", "农民", "司机",
             "骑手", "人群", "笑容", "微笑", "面孔")
ASIAN_HINTS = re.compile(
    r"\b(asian|china|chinese|japan|japanese|korea|korean|thai|thailand|vietnam|vietnamese|"
    r"taiwan|taiwanese|hong ?kong|singapore|malaysia|indonesia|indian|india|lao|laos|cambodia|"
    r"myanmar|mongol|tibet|tibetan|chinatown|geisha|kimono|hanfu|pagoda)\b|"
    r"中国|中华|亚洲|东方|日本|韩国|泰国|越南|老挝|西藏|蒙古|汉服",
    re.I,
)


# ---------------------------------------------------------------- HTTP

class Http:
    """极简 HTTP 客户端：统一 UA、超时、可选代理与 Cookie。"""

    def __init__(self, ua: str = BROWSER_UA, proxy: Optional[str] = None,
                 cookie: Optional[str] = None):
        handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy} if proxy else {})]
        self._opener = urllib.request.build_opener(*handlers)
        self.ua, self.cookie = ua, cookie
        self.timeout, self.download_timeout = 60, 180  # urllib 只接受单个超时值

    def _request(self, url: str, headers: Optional[Dict[str, str]] = None) -> urllib.request.Request:
        h = {"User-Agent": self.ua, "Accept": "*/*"}
        if self.cookie:
            h["Cookie"] = self.cookie
        h.update(headers or {})
        return urllib.request.Request(url, headers=h)

    def get_json(self, url: str, headers: Optional[Dict[str, str]] = None,
                 retries: int = 2) -> dict:
        last: Optional[Exception] = None
        for i in range(retries + 1):
            try:
                with self._opener.open(self._request(url, {"Accept": "application/json", **(headers or {})}),
                                       timeout=self.timeout) as r:
                    raw = r.read().decode("utf-8", "replace")
                if raw.lstrip().startswith("<"):
                    hint = "（返回的是网页而不是 JSON，多半被 Cloudflare 拦截）" if "moment" in raw else ""
                    raise SpecError(f"接口没有返回 JSON：{url}{hint}")
                return json.loads(raw)
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", "replace")[:160]
                if e.code == 429 and i < retries:
                    time.sleep(5 * (i + 1))
                    continue
                raise SpecError(f"请求失败 HTTP {e.code}：{url}\n  {body}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError) as e:
                last = e
                if i < retries:
                    time.sleep(2 * (i + 1))
        raise SpecError(f"请求失败（已重试 {retries} 次）：{url}\n  {last}")

    def fetch_bytes(self, url: str, headers: Optional[Dict[str, str]] = None,
                    limit: int = 12 << 20) -> bytes:
        with self._opener.open(self._request(url, headers), timeout=self.timeout) as r:
            return r.read(limit)

    def download(self, url: str, dest: str, headers: Optional[Dict[str, str]] = None,
                 retries: int = 2) -> int:
        """流式下载到 dest；成功后返回字节数，失败时清理半成品并抛 SpecError。"""
        tmp = dest + ".part"
        for i in range(retries + 1):
            try:
                with self._opener.open(self._request(url, headers), timeout=self.download_timeout) as r, \
                        open(tmp, "wb") as f:
                    while True:
                        chunk = r.read(1 << 16)
                        if not chunk:
                            break
                        f.write(chunk)
                if os.path.getsize(tmp) > 0:
                    os.replace(tmp, dest)
                    return os.path.getsize(dest)
                raise SpecError("下载内容为空")
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, SpecError) as e:
                if i >= retries:
                    _remove(tmp)
                    raise SpecError(f"下载失败：{url}\n  {e}") from e
                time.sleep(2 * (i + 1))
        _remove(tmp)
        raise SpecError(f"下载失败：{url}")


def _remove(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


# ---------------------------------------------------------------- 凭证

def provider_keys() -> Dict[str, str]:
    """各素材源凭证：ak/key.md 优先，其次环境变量。取不到的为空串。"""
    keys = load_keys()
    return {
        "pexels": keys.get("pexels.apiKey") or os.environ.get("PEXELS_API_KEY", ""),
        "pixabay": keys.get("pixabay.apiKey") or os.environ.get("PIXABAY_API_KEY", ""),
        "unsplash": keys.get("unsplash.accessKey") or os.environ.get("UNSPLASH_ACCESS_KEY", ""),
        "pexels_proxy": keys.get("pexels.proxy") or os.environ.get("PEXELS_PROXY", ""),
        "pexels_ua": keys.get("pexels.userAgent", ""),
        "pexels_secret": keys.get("pexels.secretKey", ""),
    }


def load_cookie_header(path: str = PEXELS_COOKIE_PATH) -> Optional[str]:
    """把 Netscape 格式的 Cookie 文件拼成 Cookie 请求头；文件不存在返回 None。"""
    if not os.path.exists(path):
        return None
    pairs: List[str] = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or (line.startswith("#") and not line.startswith("#HttpOnly_")):
                continue
            parts = line.split("\t")
            if len(parts) >= 7:
                pairs.append(f"{parts[5]}={parts[6]}")
    return "; ".join(pairs) or None


def provider_available(name: str, keys: Dict[str, str]) -> bool:
    if name == "coverr":
        return True
    if name == "pexels-web":
        return os.path.exists(PEXELS_COOKIE_PATH)
    return bool(keys.get(name))


def missing_key_hint(name: str) -> str:
    where = {
        "pexels": "https://www.pexels.com/api/account/  → ak/key.md 加一行 `- pexels.apiKey: <Key>`",
        "pixabay": "https://pixabay.com/api/docs/      → ak/key.md 加一行 `- pixabay.apiKey: <Key>`",
        "unsplash": "https://unsplash.com/developers     → ak/key.md 加一行 `- unsplash.accessKey: <Key>`",
        "pexels-web": "ak/pexels-cookie.txt（且出口 IP / UA 须与导出 Cookie 的浏览器一致）",
    }
    return where.get(name, "")


# ---------------------------------------------------------------- 候选

class Candidate:
    """不同素材源统一成的候选；后面的过滤、排序、下载只认这个结构。"""

    def __init__(self, provider: str, cid: str, url: str, title: str = "",
                 duration: float = 0.0, width: int = 0, height: int = 0,
                 thumb: Optional[str] = None, page: str = "", tags: Optional[List[str]] = None,
                 premium: bool = False, ai: bool = False, kind: str = "video",
                 preview: Optional[str] = None, downloads: int = 0):
        self.provider, self.id, self.url = provider, str(cid), url
        self.title, self.duration = (title or "").strip(), float(duration or 0)
        self.width, self.height = int(width or 0), int(height or 0)
        self.thumb, self.page = thumb, page
        self.tags = [t for t in (tags or []) if isinstance(t, str) and t.strip()]
        self.premium, self.ai, self.kind = bool(premium), bool(ai), kind
        self.preview, self.downloads = preview, int(downloads or 0)
        self.meta_people = False
        self.vision: Optional[dict] = None
        self.reject = ""  # 非空表示被哪条规则排除

    @property
    def long_side(self) -> int:
        return max(self.width, self.height)

    @property
    def vertical(self) -> Optional[bool]:
        if not self.width or not self.height:
            return None
        return self.height > self.width


def slug_tags(url: str) -> List[str]:
    """从页面地址取 slug 词当标签（Pexels 官方 API 不返回标题）。"""
    try:
        seg = urllib.parse.urlparse(url).path.strip("/").split("/")[-1]
    except ValueError:
        return []
    return [w for w in re.split(r"[-_]+", seg) if w and not w.isdigit()]


def _pick_variant(files: List[dict], min_long: int, max_long: int) -> Optional[dict]:
    """多档分辨率里挑：优先「够用且最小」的那档，其次任意够用的，最后最大的一档。"""
    usable = [f for f in files if f.get("width") and f.get("height") and f.get("link")]
    if not usable:
        return None
    long = lambda f: max(int(f["width"]), int(f["height"]))  # noqa: E731
    ok = [f for f in usable if min_long <= long(f) <= max_long]
    if ok:
        return min(ok, key=long)
    big = [f for f in usable if long(f) >= min_long]
    return min(big, key=long) if big else max(usable, key=long)


# ---------------------------------------------------------------- 各素材源

def search_coverr(http: Http, term: str, page: int, page_size: int, sort: str = ""
                  ) -> Tuple[List[Candidate], int]:
    params = {"query": term, "page": page, "page_size": min(page_size, 100)}
    if sort and sort != "relevance":
        params["sort"] = sort
    data = http.get_json(f"{COVERR_API}/videos?{urllib.parse.urlencode(params)}")
    out = [c for c in (_coverr_one(h) for h in (data.get("hits") or [])) if c]
    return out, int(data.get("total") or 0)


def _coverr_one(h: dict) -> Optional[Candidate]:
    urls = h.get("urls") or {}
    if not urls.get("mp4"):
        return None
    return Candidate(
        provider="coverr", cid=h.get("id"), url=urls["mp4"],
        title=h.get("title") or "", duration=float(h.get("duration") or 0),
        width=int(h.get("max_width") or 0), height=int(h.get("max_height") or 0),
        thumb=h.get("thumbnail"), page=f"https://coverr.co/videos/{h.get('id')}",
        tags=[t for t in (h.get("search_keywords") or []) if isinstance(t, str)],
        premium=bool(h.get("is_premium")), ai=bool(h.get("is_ai_generated")),
        downloads=int(h.get("downloads") or 0),
    )


def get_coverr(http: Http, cid: str) -> Optional[Candidate]:
    data = http.get_json(f"{COVERR_API}/videos/{urllib.parse.quote(str(cid))}")
    return _coverr_one(data) if data.get("id") else None


def search_pexels(http: Http, term: str, page: int, page_size: int, orientation: str, api_key: str
                  ) -> Tuple[List[Candidate], int]:
    params = {"query": term, "per_page": min(page_size, 80), "page": page}
    if orientation in ("portrait", "landscape", "square"):
        params["orientation"] = orientation
    data = http.get_json(f"{PEXELS_API}/search?{urllib.parse.urlencode(params)}",
                         {"Authorization": api_key})
    out: List[Candidate] = []
    for v in data.get("videos") or []:
        files = [f for f in (v.get("video_files") or []) if f.get("file_type") == "video/mp4"]
        best = _pick_variant(files, 720, 4096)
        if not best:
            continue
        page_url = v.get("url") or f"https://www.pexels.com/video/{v.get('id')}/"
        out.append(Candidate(
            provider="pexels", cid=v.get("id"), url=best["link"],
            title=" ".join(slug_tags(page_url)), duration=float(v.get("duration") or 0),
            width=int(best["width"]), height=int(best["height"]),
            thumb=v.get("image"), page=page_url, tags=slug_tags(page_url),
        ))
    return out, int(data.get("total_results") or 0)


def search_pexels_web(http: Http, term: str, page: int, page_size: int, secret: str
                      ) -> Tuple[List[Candidate], int]:
    """Pexels 网页内部接口（Cookie 模式）。Cloudflare 的 cf_clearance 绑定签发时的出口 IP
    与浏览器 UA，换机器直接用会被拦；被拦时给出明确提示而不是静默失败。"""
    params = {"query": term, "per_page": min(page_size, 80), "page": page}
    try:
        data = http.get_json(
            f"{PEXELS_WEB_API}?{urllib.parse.urlencode(params)}",
            {"secret-key": secret or "H2jk9uKnhRmL6WPwh89zBezWvr"},
        )
    except SpecError as e:
        if "403" in str(e) or "网页" in str(e):
            raise SpecError(
                "Pexels 网页接口被 Cloudflare 拦截。cf_clearance 绑定签发时的出口 IP 与浏览器 UA，"
                "这台机器的出口与导出 Cookie 的浏览器不一致。\n"
                "解决办法：① 改用官方 API Key（推荐）：https://www.pexels.com/api/account/ ，"
                "在 ak/key.md 加一行 `- pexels.apiKey: <Key>`；② 或给这台机器配与浏览器相同的代理，"
                "并在 ak/key.md 写 pexels.proxy 与 pexels.userAgent 后重试。"
            ) from None
        raise
    root = data.get("data") if isinstance(data.get("data"), dict) else {}
    out: List[Candidate] = []
    for item in root.get("media") or []:
        attr = item.get("attributes") or {}
        files = [dict(f, link=f.get("link")) for f in (attr.get("video_files") or [])]
        best = _pick_variant(files, 720, 4096)
        if not best:
            continue
        out.append(Candidate(
            provider="pexels-web", cid=item.get("id") or attr.get("id"), url=best["link"],
            title=attr.get("title") or "", duration=float(attr.get("duration") or 0),
            width=int(best["width"]), height=int(best["height"]),
            thumb=attr.get("image"), page=attr.get("url") or "",
            tags=[str(t) for t in (attr.get("tags") or [])],
        ))
    return out, int(root.get("total_count") or 0)


def search_pixabay(http: Http, term: str, page: int, page_size: int, api_key: str
                   ) -> Tuple[List[Candidate], int]:
    params = {"key": api_key, "q": term, "per_page": min(page_size, 100), "page": page,
              "video_type": "all"}
    data = http.get_json(f"{PIXABAY_API}?{urllib.parse.urlencode(params)}")
    out: List[Candidate] = []
    for h in data.get("hits") or []:
        videos = h.get("videos") or {}
        variants = [dict(v, link=v.get("url")) for v in videos.values() if isinstance(v, dict)]
        best = _pick_variant(variants, 720, 4096)
        if not best:
            continue
        pid = h.get("picture_id")
        tags = [t.strip() for t in str(h.get("tags") or "").split(",") if t.strip()]
        out.append(Candidate(
            provider="pixabay", cid=h.get("id"), url=best["link"],
            title=" ".join(tags), duration=float(h.get("duration") or 0),
            width=int(best["width"]), height=int(best["height"]),
            thumb=f"https://i.vimeocdn.com/video/{pid}_640x360.jpg" if pid else None,
            page=h.get("pageURL") or "", tags=tags,
            preview=(videos.get("tiny") or {}).get("url"),
        ))
    return out, int(data.get("totalHits") or 0)


def search_unsplash(http: Http, term: str, page: int, page_size: int, orientation: str,
                    access_key: str) -> Tuple[List[Candidate], int]:
    params = {"query": term, "per_page": min(page_size, 30), "page": page}
    if orientation in ("portrait", "landscape", "squarish"):
        params["orientation"] = orientation
    data = http.get_json(f"{UNSPLASH_API}/search/photos?{urllib.parse.urlencode(params)}",
                         {"Authorization": f"Client-ID {access_key}"})
    out: List[Candidate] = []
    for p in data.get("results") or []:
        raw = (p.get("urls") or {}).get("raw") or ""
        if not raw:
            continue
        dl = f"{raw}{'&' if '?' in raw else '?'}w=2400&q=85&fm=jpg"
        out.append(Candidate(
            provider="unsplash", cid=p.get("id"), url=dl, kind="image",
            title=p.get("alt_description") or p.get("description") or "",
            width=int(p.get("width") or 0), height=int(p.get("height") or 0),
            thumb=(p.get("urls") or {}).get("small"),
            page=(p.get("links") or {}).get("html") or "",
            tags=[w for w in re.split(r"[-\s]+", p.get("slug") or "") if w],
            preview=(p.get("links") or {}).get("download_location"),
        ))
    return out, int(data.get("total") or 0)


def run_search(provider: str, http: Http, term: str, page: int, page_size: int,
               orientation: str, keys: Dict[str, str], sort: str = "") -> Tuple[List[Candidate], int]:
    if provider == "coverr":
        return search_coverr(http, term, page, page_size, sort)
    if provider == "pexels":
        return search_pexels(http, term, page, page_size, orientation, keys["pexels"])
    if provider == "pexels-web":
        return search_pexels_web(http, term, page, page_size, keys["pexels_secret"])
    if provider == "pixabay":
        return search_pixabay(http, term, page, page_size, keys["pixabay"])
    if provider == "unsplash":
        return search_unsplash(http, term, page, page_size, orientation, keys["unsplash"])
    raise SpecError(f"未知素材源 {provider}，可选：{', '.join(PROVIDER_NOTE)}")


# ---------------------------------------------------------------- 「不出现外国人」

def has_people_words(text: str) -> bool:
    """标题 / 标签里是否出现「人」相关词（英文按整词 / 复合词后缀，中文按子串）。"""
    if not text:
        return False
    low = text.lower()
    if any(w in low for w in PEOPLE_ZH):
        return True
    for tok in re.findall(r"[a-z]+", low):
        if tok in PEOPLE_EXCEPTIONS:
            continue
        if tok in PEOPLE_EXACT:
            return True
        if any(tok.endswith(s) and len(tok) > len(s) for s in PEOPLE_SUFFIXES):
            return True
    return False


class VisionChecker:
    """用技能已配置的视觉模型看封面图，判断画面里有没有人、像不像亚洲面孔。"""

    def __init__(self, enabled: bool, http: Http):
        self.enabled = enabled
        self.http = http
        self.cfg: dict = {}
        self.key = ""
        if enabled:
            self.cfg = service_endpoints("douzimi")
            self.key = load_keys().get("douzimi.apiKey", "")
            self.enabled = bool(self.key and self.cfg.get("baseUrl"))

    def check(self, cand: Candidate, cache: Dict[str, dict]) -> dict:
        if cand.id in cache:
            return cache[cand.id]
        if not cand.thumb and cand.preview and cand.kind == "video":
            cand.thumb = _frame_from_preview(cand.preview)
        if not cand.thumb:
            return {}
        try:
            data_url = _to_data_url(self.http.fetch_bytes(cand.thumb))
            if not data_url:
                return {}
            body = {
                "model": self.cfg.get("models", {}).get("vision", "qwen3vl-8b"),
                "messages": [{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": data_url}},
                    {"type": "text", "text": VISION_PROMPT},
                ]}],
                "temperature": 0,
            }
            req = urllib.request.Request(
                self.cfg["baseUrl"] + self.cfg.get("endpoints", {}).get("chat", "/chat/completions"),
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
            )
            with urllib.request.urlopen(req, timeout=90) as r:
                resp = json.load(r)
            text = (resp.get("choices") or [{}])[0].get("message", {}).get("content", "")
            m = re.search(r"\{.*\}", text, re.S)
            info = json.loads(m.group()) if m else {}
            result = {"people": str(info.get("people", "unknown")).lower(),
                      "region": str(info.get("region", "unknown")).lower(),
                      "note": str(info.get("note", ""))[:80]}
        except Exception as e:  # 视觉服务异常不该中断取材
            result = {"people": "unknown", "region": "unknown", "note": f"视觉复核失败：{type(e).__name__}"}
        cache[cand.id] = result
        return result


def judge_people(cand: Candidate, people: str, vision: VisionChecker,
                 cache: Dict[str, dict]) -> str:
    """返回排除原因；空串表示通过。

    people 取值：any 不过滤；none 画面里不能有人；asian（默认）无人或亚洲面孔可以。
    没开视觉复核时，标题含人物词的直接排除——宁可少要，也不要混进不合适的镜头。
    """
    if people == "any":
        return ""
    cand.meta_people = has_people_words(" ".join([cand.title] + cand.tags))
    if not vision.enabled:
        return "标题含人物词（未开视觉复核）" if cand.meta_people else ""
    info = vision.check(cand, cache)
    cand.vision = info or None
    if not info:
        return "没有封面，无法复核" if cand.meta_people else ""
    has, region = info.get("people"), info.get("region")
    if has == "none":
        return ""
    if has == "unknown":
        if not cand.meta_people:
            return ""  # 看不出有没有人，但标题也没有人物词：放行
        return f"无法判断画面是否有人：{info.get('note', '')}"
    if people == "none":
        return f"画面有人：{info.get('note', '')}"
    if region == "asian":
        return ""
    if region in ("western", "african"):
        return f"画面人物不像亚洲面孔：{info.get('note', '')}"
    return f"有人但看不出地区，保守排除：{info.get('note', '')}"


def _to_data_url(raw: bytes, max_side: int = 640) -> Optional[str]:
    """封面压到长边 ≤ 640 的 JPEG data URL，省流量也省视觉模型的算力。"""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        if max(im.size) > max_side:
            r = max_side / max(im.size)
            im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None


def _frame_from_preview(url: str) -> Optional[str]:
    """没有封面图时，用预览视频截一帧当封面。"""
    import subprocess
    try:
        with tempfile.TemporaryDirectory() as td:
            mp4, jpg = os.path.join(td, "p.mp4"), os.path.join(td, "f.jpg")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": BROWSER_UA}),
                                        timeout=60) as r, open(mp4, "wb") as f:
                f.write(r.read(8 << 20))
            sp.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-frames:v", "1", jpg],
                   check=True, timeout=60)
            with open(jpg, "rb") as f:
                return _to_data_url(f.read())
    except Exception:
        return None
