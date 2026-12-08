#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stock-footage-video Mode 共享工具：模板加载、字体解析、密钥读取、素材探测与文字测量。

被 plan_stock_video.py、render_stock_video.py、tts_voiceover.py 与 fetch_materials.py
共用，不单独执行。
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import subprocess
import sys
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MODE_DIR = os.path.dirname(HERE)
SKILL_ROOT = os.path.dirname(os.path.dirname(MODE_DIR))
TEMPLATES_PATH = os.path.join(MODE_DIR, "templates", "templates.json")

# 本地私有：密钥与站点 Cookie 只存 ak/（.gitignore 已排除），仓库不携带
AK_DIR = os.path.join(SKILL_ROOT, "ak")
KEYS_PATH = os.path.join(AK_DIR, "key.md")
PEXELS_COOKIE_PATH = os.path.join(AK_DIR, "pexels-cookie.txt")

# 技能级共享资产
MATERIAL_DIR = os.path.join(SKILL_ROOT, "mp4", "down")  # 下载素材统一落点，按场景分目录
MATERIAL_INDEX = os.path.join(MATERIAL_DIR, "index.json")
BGM_DIR = os.path.join(SKILL_ROOT, "bgm")
VOICE_DIR = os.path.join(SKILL_ROOT, "voices")

AUDIO_EXTS = (".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg")
VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".webm", ".mkv")

sys.path.insert(0, os.path.join(SKILL_ROOT, "config"))
import paths as P  # noqa: E402  (config/paths.py)

# 避头尾：这些标点不能出现在行首 / 行尾
CLOSERS = set("，。、；：！？）」』》”’…—·%,.;:!?)]}")
OPENERS = set("（「『《“‘([{")


class SpecError(Exception):
    """模板或规格不满足硬性规则。"""


# ---------------------------------------------------------------- 模板与画布

@lru_cache(maxsize=1)
def load_templates() -> dict:
    with open(TEMPLATES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_template(template_id: str) -> dict:
    tpl = load_templates()["templates"].get(template_id)
    if tpl is None:
        raise SpecError(
            f"未知模板 {template_id}，可选 {sorted(load_templates()['templates'])}"
        )
    return tpl


def canvas_size(ratio: str) -> Tuple[int, int]:
    """按比例取画布像素。"""
    ratios = load_templates()["canvas"]["ratios"]
    if ratio not in ratios:
        raise SpecError(f"未知比例 {ratio}，可选：{', '.join(sorted(ratios))}")
    w, h = ratios[ratio]
    return int(w), int(h)


def default_fps() -> int:
    return int(load_templates()["canvas"]["fps"])


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    v = value.lstrip("#")
    if len(v) != 6:
        raise SpecError(f"颜色必须是 #RRGGBB：{value}")
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def color_rgb(name_or_hex: str) -> Tuple[int, int, int]:
    """解析颜色：模板调色板名（white / yellow_gold …）或 #RRGGBB。"""
    palette = load_templates()["colors"]
    if name_or_hex in palette:
        return hex_to_rgb(palette[name_or_hex])
    return hex_to_rgb(name_or_hex)


def basis_px(size_pct: float, cw: int, ch: int, basis: str = "height") -> int:
    """字号 / 线宽百分比 → 像素。size_basis=min_side 时相对画布短边。"""
    base = min(cw, ch) if basis == "min_side" else ch
    return max(1, round(size_pct / 100.0 * base))


# ---------------------------------------------------------------- 字体

def _split_font_ref(ref: str) -> Tuple[str, int]:
    """'/path/Noto.ttc#2' -> ('/path/Noto.ttc', 2)"""
    if "#" in ref:
        path, _, idx = ref.rpartition("#")
        if idx.isdigit():
            return path, int(idx)
    return ref, 0


def _user_font_path(role_cfg: dict) -> Optional[str]:
    """共享字体目录 <技能根>/font/ 里，文件名命中该角色别名的字体优先。"""
    shared_dir = os.path.join(SKILL_ROOT, load_templates()["fonts"].get("shared_dir", "font"))
    if not os.path.isdir(shared_dir):
        return None
    keys = [k.lower() for k in role_cfg.get("user_alias", [])]
    for name in sorted(os.listdir(shared_dir)):
        if not name.lower().endswith((".ttf", ".otf", ".ttc")):
            continue
        if any(k in name.lower() for k in keys):
            return os.path.join(shared_dir, name)
    return None


@lru_cache(maxsize=8)
def resolve_font_path(role: str) -> Tuple[str, int]:
    """按 templates.json 的候选顺序解析字体；共享目录里的用户字体优先。"""
    roles = load_templates()["fonts"]["roles"]
    if role not in roles:
        raise SpecError(f"未知字体角色 {role}，可选 {sorted(roles)}")
    user = _user_font_path(roles[role])
    if user:
        return user, 0
    for ref in roles[role]["candidates"]:
        path, index = _split_font_ref(ref.replace("<skill>", SKILL_ROOT))
        if os.path.exists(path):
            return path, index
    # 宋体缺失时退回粗黑体，保证能出片；规划脚本会把这次降级标出来
    if role == "song_bold":
        return resolve_font_path("sans_bold")
    raise SpecError(
        f"找不到可用的 {role} 字体。候选：{roles[role]['candidates']}；"
        f"或把字体放进 {os.path.join(SKILL_ROOT, 'font')}/（文件名含 "
        f"{' / '.join(roles[role]['user_alias'])}）。"
    )


def font_degraded(role: str) -> Optional[str]:
    """角色字体没装、被降级到别的字体时返回实际使用的角色名，否则 None。"""
    roles = load_templates()["fonts"]["roles"]
    if role not in roles:
        return None
    if _user_font_path(roles[role]):
        return None
    for ref in roles[role]["candidates"]:
        path, _ = _split_font_ref(ref.replace("<skill>", SKILL_ROOT))
        if os.path.exists(path):
            return None
    return "sans_bold" if role == "song_bold" else None


@lru_cache(maxsize=256)
def load_font(role: str, size_px: int) -> ImageFont.FreeTypeFont:
    path, index = resolve_font_path(role)
    return ImageFont.truetype(path, size_px, index=index)


# ---------------------------------------------------------------- 文字测量

def tokenize(text: str) -> List[str]:
    """CJK 单字成 token；连续的拉丁字母/数字/词内符号合成一个 token。"""
    tokens: List[str] = []
    buf = ""
    for ch in text:
        if ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        elif re.match(r"[A-Za-z0-9@_&.'\-+#]", ch):
            buf += ch
        else:
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
    if buf:
        tokens.append(buf)
    return tokens


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    """按像素宽度换行，尊重显式 \\n，并做中文避头尾。"""
    out: List[str] = []
    for para in text.split("\n"):
        if not para:
            out.append("")
            continue
        tokens = tokenize(para)
        cur: List[str] = []
        cur_w = 0.0
        for tok in tokens:
            w = font.getlength(tok)
            if cur and cur_w + w > max_width:
                if tok in CLOSERS:
                    # 避头：闭合标点跟着上一行走
                    cur.append(tok)
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
                    continue
                if cur and cur[-1] in OPENERS:
                    # 避尾：开括号挪到下一行
                    moved = cur.pop()
                    out.append("".join(cur))
                    cur, cur_w = [moved], font.getlength(moved)
                else:
                    out.append("".join(cur))
                    cur, cur_w = [], 0.0
            if w > max_width and not cur:
                # 超长单词硬切
                acc = ""
                for ch in tok:
                    if font.getlength(acc + ch) > max_width and acc:
                        out.append(acc)
                        acc = ch
                    else:
                        acc += ch
                cur, cur_w = [acc], font.getlength(acc)
                continue
            cur.append(tok)
            cur_w += w
        if cur:
            out.append("".join(cur))
    return out


def text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    """整行前进宽度（含字距，不含描边）。"""
    return float(sum(font.getlength(tok) for tok in tokenize(text)))


def visible_len(text: str) -> int:
    """可见字符数（去掉空白与强调分隔符），用于节奏与字数估算。"""
    return len(re.sub(r"[\s|/]+", "", text))


def split_sentences(text: str) -> List[str]:
    """按句末标点切句，保留标点；换行也切。用于把口播稿拆成台词句。"""
    lines: List[str] = []
    for para in text.splitlines():
        para = para.strip()
        if not para:
            continue
        for part in re.split(r"(?<=[。！？!?；;])", para):
            part = part.strip()
            if part:
                lines.append(part)
    return lines


# ---------------------------------------------------------------- 素材探测

def probe(path: str) -> dict:
    """取媒体文件的宽高、时长、帧率与是否带音轨；不可解码时抛 SpecError。"""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height,r_frame_rate", "-show_entries",
         "format=duration", "-of", "json", path],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SpecError(f"ffprobe 失败：{out.stderr.strip()}")
    data = json.loads(out.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    num, _, den = (video or {}).get("r_frame_rate", "0/1").partition("/")
    fps = (float(num) / float(den)) if (den and float(den)) else 0.0
    return {
        "width": int((video or {}).get("width", 0)),
        "height": int((video or {}).get("height", 0)),
        "fps": fps,
        "duration": float(data.get("format", {}).get("duration", 0) or 0),
        "has_video": video is not None,
        "has_audio": audio is not None,
    }


def media_duration(path: str) -> float:
    return float(probe(path)["duration"])


# ---------------------------------------------------------------- 路径与密钥

def resolve_asset(path: Optional[str], work: str) -> Optional[str]:
    """把素材路径解析成绝对路径。

    绝对路径原样保留；相对路径按「作品 temp 目录 → 作品目录 → 技能根目录 →
    当前工作目录」依次查找，找到第一个存在的就返回它的绝对路径；都不存在时
    返回作品 temp 目录下的候选路径（用于报错信息指向明确位置）。
    """
    if not path:
        return None
    if os.path.isabs(path):
        return path
    candidates = [
        os.path.join(P.temp_dir(work), path),
        os.path.join(P.work_dir(work), path),
        os.path.join(SKILL_ROOT, path),
        os.path.abspath(path),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return candidates[0]


def load_keys(path: str = KEYS_PATH) -> Dict[str, str]:
    """读 ak/key.md 里的 `- <配置段>.<字段>: <值>` 行（与 config/models.js 同一格式）。"""
    keys: Dict[str, str] = {}
    if not os.path.exists(path):
        return keys
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^-\s*([\w.]+)\s*:\s*(.+?)\s*$", line)
            if m:
                keys[m.group(1)] = m.group(2)
    return keys


def service_endpoints(section: str = "mimo") -> dict:
    """从 config/models.js 取某个服务段的 baseUrl / endpoints / models（不含密钥）。

    models.js 是模型名与端点的权威来源，这里用 node 读一次，避免在 Python 里再抄一份。
    node 不可用时退回文档里的默认值。
    """
    defaults = {
        "mimo": {
            "baseUrl": "https://token-plan-cn.xiaomimimo.com",
            "endpoints": {"chat": "/v1/chat/completions"},
            "models": {
                "tts": "mimo-v2.5-tts",
                "voiceClone": "mimo-v2.5-tts-voiceclone",
                "voiceDesign": "mimo-v2.5-tts-voicedesign",
            },
        },
        "douzimi": {
            "baseUrl": "http://cf.douzimi.com:58728/v1",
            "endpoints": {"chat": "/chat/completions"},
            "models": {"vision": "qwen3vl-8b"},
        },
    }
    if section in defaults and not os.path.exists(os.path.join(SKILL_ROOT, "config", "models.js")):
        return defaults[section]
    js = (
        "const c=require(process.argv[1]);const s=c[process.argv[2]]||{};"
        "console.log(JSON.stringify({baseUrl:s.baseUrl,endpoints:s.endpoints||{},models:s.models||{}}))"
    )
    try:
        out = subprocess.run(
            ["node", "-e", js, os.path.join(SKILL_ROOT, "config", "models.js"), section],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode == 0 and out.stdout.strip():
            data = json.loads(out.stdout)
            if data.get("baseUrl"):
                return data
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    return defaults.get(section, {})


# ---------------------------------------------------------------- 背景音乐

def bgm_pool_dir(name: str) -> Optional[str]:
    """按目录名或别名找曲库目录（不区分大小写，支持子串匹配）。"""
    if not name or not os.path.isdir(BGM_DIR):
        return None
    low = name.lower()
    dirs = sorted(d for d in os.listdir(BGM_DIR) if os.path.isdir(os.path.join(BGM_DIR, d)))
    for d in dirs:
        if d.lower() == low:
            return os.path.join(BGM_DIR, d)
    aliases = load_templates()["bgm_pools"]
    for d in dirs:
        for alias in aliases.get(d, {}).get("aliases", []):
            if alias.lower() == low:
                return os.path.join(BGM_DIR, d)
    for d in dirs:
        if low in d.lower():
            return os.path.join(BGM_DIR, d)
    for d in dirs:
        for alias in aliases.get(d, {}).get("aliases", []):
            if low and (low in alias.lower() or alias.lower() in low):
                return os.path.join(BGM_DIR, d)
    return None


def list_bgm(pool_dir: str) -> List[str]:
    """递归列出曲库里的音频文件，按文件名排序（保证 pool:N 取曲可复现）。"""
    found: List[str] = []
    for root, _dirs, files in os.walk(pool_dir):
        for name in files:
            if name.lower().endswith(AUDIO_EXTS):
                found.append(os.path.join(root, name))
    return sorted(found, key=lambda p: os.path.relpath(p, pool_dir))


def pick_bgm(choice: Optional[str], work: str, seed: Optional[int] = None,
              min_duration: float = 0.0) -> Optional[str]:
    """解析 BGM 取值：文件路径 / 曲库名或别名 / pool:N / none。

    只给曲库名时按「作品名 + 取值 (+ seed)」做可复现的随机选择，同一支作品
    重复规划拿到的是同一首。min_duration > 0 时，随到的曲子太短就改选曲库里最长的那首。
    """
    if not choice or choice.lower() in ("none", "无", "不要"):
        return None
    if os.path.isabs(choice) and os.path.isfile(choice):
        return choice
    rel = resolve_asset(choice, work)
    if rel and os.path.isfile(rel):
        return rel
    if choice.lower().startswith("pool:"):
        rest = choice[5:]
        pool_name, _, idx = rest.partition(":")
        pool_dir = bgm_pool_dir(pool_name) if pool_name else None
        if pool_dir is None:
            raise SpecError(f"找不到曲库 {pool_name!r}，可选：{', '.join(sorted(os.listdir(BGM_DIR)))}")
        tracks = list_bgm(pool_dir)
        if not tracks:
            raise SpecError(f"曲库 {pool_name} 里没有音频文件")
        if idx:
            n = int(idx)
            if not 1 <= n <= len(tracks):
                raise SpecError(f"pool:{pool_name}:{n} 超出范围，共 {len(tracks)} 首")
            return tracks[n - 1]
        return tracks[0]
    pool_dir = bgm_pool_dir(choice)
    if pool_dir is None:
        raise SpecError(
            f"找不到 BGM：{choice!r}（既不是文件，也不是曲库名；曲库见 {BGM_DIR}）"
        )
    tracks = list_bgm(pool_dir)
    if not tracks:
        raise SpecError(f"曲库 {choice} 里没有音频文件")
    rng = random.Random(f"{work}|{choice}|{seed if seed is not None else ''}")
    track = rng.choice(tracks)
    if min_duration and media_duration(track) < min_duration:
        # 曲库里随到太短的曲子（例如 15 秒曲库里的 6 秒片段）：改选最长的那首
        track = max(tracks, key=lambda t: (media_duration(t), t))
    return track


# ---------------------------------------------------------------- 素材库索引

def material_index_path(root: str = MATERIAL_DIR) -> str:
    return os.path.join(root, "index.json")


def load_material_index(root: str = MATERIAL_DIR) -> dict:
    """读 <root>/index.json；没有就返回空索引。"""
    path = material_index_path(root)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise SpecError(f"素材索引损坏：{path}（{e}）")
    return {"version": 1, "items": {}}


def save_material_index(index: dict, root: str = MATERIAL_DIR) -> None:
    os.makedirs(root, exist_ok=True)
    path = material_index_path(root)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def material_files(scene_dir: str) -> List[str]:
    """列出一个场景目录下的视频文件（不递归，按文件名排序）。"""
    if not os.path.isdir(scene_dir):
        return []
    return sorted(
        os.path.join(scene_dir, n) for n in os.listdir(scene_dir)
        if n.lower().endswith(VIDEO_EXTS) and not n.startswith(".")
    )


# ---------------------------------------------------------------- 杂项

def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def safe_name(text: str, limit: int = 48) -> str:
    """把任意文案变成安全的文件名片段：保留中英文、数字与 -_，其余压成 _。"""
    s = re.sub(r"[^\w一-鿿-]+", "_", text).strip("_")
    s = re.sub(r"_+", "_", s)
    return (s[:limit].strip("_")) or "unnamed"


def next_version_in(work_dir: str, work: str) -> int:
    """成片版本号：作品目录里已有 <作品名>-成片-vN.mp4 的最大 N 加一（不覆盖旧版本）。"""
    prefix = f"{work}-成片-v"
    versions = [0]
    if os.path.isdir(work_dir):
        for name in os.listdir(work_dir):
            tail = name[len(prefix):-len(".mp4")] if name.startswith(prefix) and name.endswith(".mp4") else ""
            if tail.isdigit():
                versions.append(int(tail))
    return max(versions) + 1


def next_output_path(work: str, output: Optional[str] = None, work_dir: Optional[str] = None
                     ) -> str:
    """成片路径：spec 里写了 output 就按作品目录解析，否则 <作品名>-成片-vN.mp4。"""
    root = work_dir or P.work_dir(work)
    if output:
        return output if os.path.isabs(output) else os.path.join(root, output)
    return os.path.join(root, f"{work}-成片-v{next_version_in(root, work)}.mp4")
