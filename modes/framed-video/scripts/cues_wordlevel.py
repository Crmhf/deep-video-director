#!/usr/bin/env python3
"""用「whisper 词级时间轴 + 云端 ASR 文字」重建一支的字幕 cue。

为什么要重做（国产历史剧方案 H1 的踩坑记录）：
  1. 只靠「旧计划片段」的 whisper cue 池吸附行首，窗口比旧片段早时
     整条字幕会被推到几十秒之后（实测片头 54 秒无字幕）；
  2. 云端 ASR 的分段是 12 秒一坨，句子内部没有停顿点，行首只能靠比例插值，
     差个一秒多；
  3. **whisper.cpp 开 --vad 时，token 级时间戳是「去掉静音后」的压缩时间**，
     会越走越偏（实测偏 12–16 秒），而**段级**时间戳是原片时间、对的。

做法：
  1. whisper-cli 对**这一支的片段**跑一遍，拿词级时间戳；
  2. 段内把 token 时间按比例拉回该段的绝对区间（修正 VAD 压缩漂移）；
  3. 文字仍用云端 ASR（更准，whisper 会把「诸侯」听成「诸公」）；
  4. 用 difflib 把 ASR 的字符序列对齐到 whisper 的字符序列，
     把 whisper 的时间赋给 ASR 的每个字 —— 文字准、时间准；
  5. 按标点切 8–MAX_CHARS 字的行：句末标点 > 逗号/顿号 > 硬断，
     硬断时若下一个字是句末标点就带上它（免得出现以「。」开头的行）。

用法：
  python3 cues_wordlevel.py --plan <plan.json> --no 108 \\
      --asr-dir <云端ASR的srt目录> --src-dir <主体视频目录> \\
      --out <out.json> [--whisper-json <已有结果>] [--max-chars 18]
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys

WHISPER_CLI = os.environ.get(
    "WHISPER_CLI", "/home/cfcloud/app/whisper/whisper.cpp/build/bin/whisper-cli")
WHISPER_MODEL = os.environ.get(
    "WHISPER_MODEL", "/home/cfcloud/app/whisper/models/ggml-large-v3-turbo-q8_0.bin")
VAD_MODEL = os.environ.get(
    "VAD_MODEL", "/home/cfcloud/app/whisper/models/ggml-silero-v5.1.2.bin")
WORK = "/tmp/wl_cues"
CARDS_JSON = "/tmp/cards.json"      # 每集开头的题卡区间（黑底书法），那上面不挂字幕
# 行首/行尾不能出现的虚词（裁切后常留下半个词）
LEAD_JUNK = "的地得了着过而且但也就又和与或及把被让使向从对为以于之其乃则且若如们等很更太挺是有在"

MIN_CHARS, MAX_CHARS = 8, 18
SOFT_MIN_CHARS = 14         # 逗号处断行时，这一行至少要这么长（太短的句子不必拆碎）

# ASR 常见错字 → 史书正名（人物要严格按史实，不能照抄转写稿的错字）
NAME_FIX = {
    "应人": "嬴人",        # 秦穆公近臣嬴地（孟嬴），嬴姓国人
    "赛叔": "蹇叔", "塞叔": "蹇叔",
    "百里西": "百里奚", "百里溪": "百里奚",
    "赢地": "嬴地", "赢人": "嬴人",
    "齐恒公": "齐桓公",
    "晏英": "晏婴", "管中": "管仲",
    "孟明士": "孟明视", "重尔": "重耳",
    "专猪": "专诸", "要梨": "要离",
}
MAX_SEC = 6.5
MIN_SEC = 1.0


def to_secs(ts):
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def srt_time(t):
    t = t.replace(",", ".")
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def parse_srt(path):
    raw = open(path, encoding="utf-8").read()
    out = []
    for m in re.finditer(
            r"(\d\d:\d\d:\d\d[,.]\d\d\d) --> (\d\d:\d\d:\d\d[,.]\d\d\d)\n(.*?)\n",
            raw, re.S):
        out.append((srt_time(m.group(1)), srt_time(m.group(2)),
                    m.group(3).replace("\n", " ").strip()))
    return out


def whisper_chars(json_path, base):
    """whisper 词级 token -> [(绝对时间, 字)]。

    注意：开 --vad 时 whisper.cpp 的 **token** 时间戳是「去掉静音后」的压缩时间，
    会比真实时间越走越偏（108 实测偏 12–16 秒）；而 **段** 的时间戳是原片时间、对的。
    所以段内把 token 时间按比例拉回该段的首尾，段间用段的时间。
    """
    j = json.load(open(json_path, encoding="utf-8"))
    tl = []
    for s in j["transcription"]:
        seg_a = base + to_secs(s["timestamps"]["from"])
        seg_b = base + to_secs(s["timestamps"]["to"])
        toks = [t for t in (s.get("tokens") or []) if not t["text"].startswith("[_")]
        if not toks:
            continue
        ta = to_secs(toks[0]["timestamps"]["from"])
        tb = to_secs(toks[-1]["timestamps"]["to"])
        span = (tb - ta) or 1.0
        seg_span = (seg_b - seg_a) or 1.0
        for tk in toks:
            txt = tk["text"]
            n = len(txt)
            if n == 0:
                continue
            fa = (to_secs(tk["timestamps"]["from"]) - ta) / span
            fb = (to_secs(tk["timestamps"]["to"]) - ta) / span
            a = seg_a + max(0.0, fa) * seg_span
            b = seg_a + max(0.0, fb) * seg_span
            if b <= a:
                b = a + 0.06
            for i, ch in enumerate(txt):
                tl.append((a + (b - a) * i / n, ch))
    tl.sort(key=lambda x: x[0])
    return tl


def detect_pauses(wav, noise_db=-33, min_dur=0.30):
    """用 ffmpeg 的 silencedetect 找片段里的停顿（相对片段起点）。

    换人说话的地方一定有停顿（≥0.3 秒）——ASR 稿的逗号不一定标得准，
    但声音里的空档是实的。字幕按停顿断开，就不会把两个人的话并成一行。
    """
    out = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", wav, "-af",
         f"silencedetect=noise={noise_db}dB:d={min_dur}", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120)
    pauses = []
    start = None
    for line in out.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            end = float(line.split("silence_end:")[1].split()[0])
            pauses.append((start, end))
            start = None
    return pauses


def mimo_chars(segs, s0, e0):
    """ASR 分段 -> [(绝对时间, 字, 该句起点)]；跨界的分段保留整段文字。"""
    tl = []
    for a, b, txt in segs:
        if b <= s0 or a >= e0:
            continue
        n = len(txt)
        if n == 0 or b <= a:
            continue
        for i, ch in enumerate(txt):
            t = a + (b - a) * (i + 0.5) / n
            tl.append((t, ch, a))
    return tl


def align(mimo_tl, wh_tl):
    """把 whisper 的时间赋给 ASR 的每个字。

    返回 (times, kind)：kind 标出每个字的对齐情况
    - equal：两边的字一致（**可靠**，是「这句确实在片段里被说出来」的锚点）；
    - replace：字对不上但位置对应（ASR「夏与戎狄」/ whisper「下雨荣敌」）；
    - none：whisper 没听到（中间漏词）。
    首尾的 replace/none 是片段外的话，裁剪时按时间另行处理。
    """
    a = "".join(c for _, c, _ in mimo_tl)
    b = "".join(c for _, c in wh_tl)
    n = len(a)
    times = [None] * n
    kind = ["none"] * n
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = wh_tl[j1 + k][0]
                kind[i1 + k] = "equal"
        elif tag == "replace":
            span = max(1, j2 - j1)
            for k in range(i2 - i1):
                jj = j1 + min(span - 1, int((j2 - j1) * k / max(1, i2 - i1)))
                times[i1 + k] = wh_tl[jj][0]
                kind[i1 + k] = "replace"
    # 未对齐的：取前后最近的已对齐时间线性插值
    known = [i for i, t in enumerate(times) if t is not None]
    if not known:
        return [t for t, _, _ in mimo_tl], ["equal"] * n
    for i in range(n):
        if times[i] is None:
            lo = max([k for k in known if k < i], default=known[0])
            hi = min([k for k in known if k > i], default=known[-1])
            if hi == lo:
                times[i] = times[lo]
            else:
                f = (i - lo) / (hi - lo)
                times[i] = times[lo] + (times[hi] - times[lo]) * f
    return times, kind


def trim_to_window(chars, times, kind, asr_times, seg_starts, s0, e0,
                   tol=0.35):
    """裁掉**片段外**说的话。

    whisper 只转写了片段内的声音，所以「两边都对得上」的那段（kind == equal）
    一定在片段里；它前面的多半是剪辑点之前说的，它后面的是片段之后的。
    首尾这两段再按 ASR 自己的时间戳筛一遍（切进来的一小截要留下）。
    另外：若首句是剪辑点切在半截的，句首那个没头的尾巴（「…无视秦国，」里的
    「秦国，」）删掉，否则观众会看到一句自己没听见的话。
    """
    n = len(chars)
    eq = [i for i in range(n) if kind[i] == "equal"]
    if not eq:
        keep = [True] * n
    else:
        first, last = eq[0], eq[-1]
        keep = [True] * n
        for i in range(first):                       # 片段之前的
            keep[i] = asr_times[i] >= s0 - tol
        for i in range(last + 1, n):                 # 片段之后的
            keep[i] = asr_times[i] <= e0 + tol
        # 末尾紧跟句末标点的留下（那标点是被说到的，只是 ASR 的时间戳偏晚）
        if last + 1 < n and chars[last + 1] in "。！？…":
            keep[last + 1] = True
    lo = 0
    while lo < n and not keep[lo]:
        lo += 1
    hi = n - 1
    while hi >= lo and not keep[hi]:
        hi -= 1
    if lo > hi:
        return [], [], []
    if seg_starts[lo] < s0 - 0.2:                    # 首句被剪辑点切断了
        frag = "".join(chars[lo:hi + 1])
        cut = min([p for p in (frag.find("，"), frag.find("、")) if p >= 0]
                  or [-1])
        if 0 <= cut <= 6:                            # 尾巴不超过 6 字，删掉
            lo += cut + 1
    return chars[lo:hi + 1], times[lo:hi + 1], seg_starts[lo:hi + 1]


def split_by_pauses(lines, times, pauses):
    """行内若夹着一段停顿（换人说话），在停顿处再断一刀。

    times 是每个字的时间；pauses 是 (起, 止) 的停顿区间（相对片段起点）。
    """
    if not pauses:
        return lines
    out = []
    idx = 0
    for ln in lines:
        n = len(ln)
        t0 = times[idx]
        t1 = times[idx + n - 1]
        base = idx
        idx += n
        inside = [(a, b) for a, b in pauses if a > t0 + 0.05 and b < t1 - 0.05]
        if not inside or n < 4:
            out.append(ln)
            continue
        cuts = []
        for a, b in inside:
            mid = (a + b) / 2
            best = None
            for k in range(n):
                d = abs(times[base + k] - mid)
                if best is None or d < best[0]:
                    best = (d, k)
            cuts.append(best[1])
        prev = 0
        for c in sorted(set(cuts)):
            if c <= prev or (c - prev) < 2:
                continue
            out.append(ln[prev:c])
            prev = c
        if prev < n:
            out.append(ln[prev:])
    return out


def merge_tiny(lines, min_chars=2):
    """把只有一两个字的碎行并回上一行（「嗯」「哦」这种）。"""
    out = []
    for ln in lines:
        if out and len(ln.strip()) < min_chars:
            out[-1] = out[-1] + ln
        else:
            out.append(ln)
    return out


# ---- 说话人语速与阅读节奏 ----
# 字幕要能被读完：读得快的人允许扫得快，读得慢的人字幕留久一点。
READ_CPS_SLOW = 4.5      # 语速慢时的阅读速度下限（字/秒）
READ_CPS_FAST = 7.5      # 语速快时的阅读速度上限（字/秒）
LEAD_IN = 0.05           # 字幕比语音早一点点出现，跟手


def slice_times(lines, times):
    """把逐字时间按行切开，返回每行自己的时间序列。"""
    out = []
    idx = 0
    for ln in lines:
        n = len(ln)
        if idx + n > len(times):
            out.append(times[idx:])
            break
        out.append(times[idx:idx + n])
        idx += n
    return out


def clean_edges_ts(lines, slices):
    """首行去掉行首虚词、末行去掉行尾虚词；时间切片同步裁剪。"""
    out_l, out_s = [], []
    for i, (ln, ts) in enumerate(zip(lines, slices)):
        s, e = 0, len(ln)
        if i == 0:
            while s < e and ln[s] in LEAD_JUNK:
                s += 1
        if i == len(lines) - 1:
            while e > s and ln[e - 1] in LEAD_JUNK:
                e -= 1
        if e <= s:
            continue
        out_l.append(ln[s:e])
        out_s.append(ts[s:e])
    return out_l, out_s


def split_fast_lines(lines, slices, cps_by_line, max_cps=READ_CPS_FAST, min_split=10):
    """说话人说得比阅读还快时，把这一行拆成两半。

    一行 18 字如果 1.5 秒说完，字幕根本来不及读；拆成两行后每行只需要
    读一半的字，跟得上语音。拆点取最接近中点的标点。
    """
    out_l, out_s, out_c = [], [], []
    for ln, ts, cp in zip(lines, slices, cps_by_line):
        if cp <= max_cps or len(ln) < min_split or len(ts) != len(ln):
            out_l.append(ln)
            out_s.append(ts)
            out_c.append(cp)
            continue
        mid = len(ln) // 2
        cands = [i for i, ch in enumerate(ln) if ch in "，、；：,;:"]
        if not cands:
            cands = [i for i, ch in enumerate(ln) if ch in "。！？；…"]
        if not cands:
            out_l.append(ln)
            out_s.append(ts)
            out_c.append(cp)
            continue
        cut = min(cands, key=lambda i: abs(i - mid)) + 1
        if cut < 4 or len(ln) - cut < 3:
            out_l.append(ln)
            out_s.append(ts)
            out_c.append(cp)
            continue
        a, b = ln[:cut], ln[cut:]
        ta, tb = ts[:cut], ts[cut:]
        da = max((ta[-1] - ta[0]) if len(ta) > 1 else 0.3, 0.3)
        db = max((tb[-1] - tb[0]) if len(tb) > 1 else 0.3, 0.3)
        out_l.append(a)
        out_s.append(ta)
        out_c.append(len(a) / da)
        out_l.append(b)
        out_s.append(tb)
        out_c.append(len(b) / db)
    return out_l, out_s, out_c


def split_lines(chars):
    """把文字切成字幕行。

    断行规则（优先级从高到低）：
    1. 句末标点（。！？；…）——必断；
    2. 逗号/顿号——**要断**，但前提是「这一行够长（≥5 字）且断完剩下的那段
       也够长（≥5 字）」，否则会切出一堆碎行；
    3. 硬断——一行超过 MAX_CHARS 时，优先在行内最后一个逗号处断，
       实在没有逗号才切字。

    为什么要第 2 条的「两边都够长」：只按「够长才断」会把一句话切在半截
    （实测「苦心经营了十余年，好不容易才等到如此之时机」被切成
    「…好不容易才等到如此」+「之时机」），观众看着像话没说完。
    换人说话由**停顿**来断（split_by_pauses），不靠标点。
    """
    END = "。！？；…"
    SOFT = "，、"
    MINL = 5
    lines, cur = [], ""
    i, n = 0, len(chars)
    while i < n:
        ch = chars[i]
        cur += ch
        i += 1
        if ch in END:
            lines.append(cur)
            cur = ""
            continue
        if ch in SOFT and len(cur) >= MINL:
            nxt = 0                      # 断点到下一个标点之间还剩几个字
            for c in chars[i:]:
                if c in END or c in SOFT:
                    break
                nxt += 1
            if nxt >= MINL:
                lines.append(cur)
                cur = ""
                continue
        if len(cur) >= MAX_CHARS:
            cut = max(cur.rfind(c) for c in SOFT)      # cur 内 0-based 下标
            if cut + 1 >= MINL:
                lines.append(cur[:cut + 1])
                cur = cur[cut + 1:]
                continue
            if i < n and chars[i] in END:               # 带上后面的句末标点
                cur += chars[i]
                i += 1
            lines.append(cur)
            cur = ""
    if cur.strip():
        if lines and len(lines[-1]) + len(cur) <= MAX_CHARS + 2:
            lines[-1] += cur
        else:
            lines.append(cur)
    return lines


def load_cards(path=CARDS_JSON):
    """题卡区间表：{集名: 题卡结束秒}。"""
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}


def build(asr_srt, s0, e0, wh_json, pauses=None, card_end=0.0):
    segs = parse_srt(asr_srt)
    mtl = mimo_chars(segs, s0, e0)
    wtl = whisper_chars(wh_json, s0)
    times, kind = align(mtl, wtl)
    # whisper 没听清时（老录音、轻声、口音），时间轴和文字都对不上，
    # 裁剪会把台词切成「与误听重合的那几个字」，字幕全错。
    # 这时退回纯 ASR 时间轴：文字用 ASR 的（更准），时间粗一点但至少是原话。
    eq_n = sum(1 for k in kind if k == "equal")
    if wtl and eq_n / max(1, len(kind)) < 0.45:
        times = [t for t, _, _ in mtl]
        kind = ["equal"] * len(kind)
    # 裁掉片段外的话
    chars, times, _ = trim_to_window(
        [c for _, c, _ in mtl], times, kind, [t for t, _, _ in mtl],
        [ss for _, _, ss in mtl], s0, e0)
    # 人名按史书订正（转写稿的错字不能照抄）
    fixed = []
    for c in chars:
        fixed.append(NAME_FIX.get(c, c))
    chars = fixed
    lines = split_lines(chars)
    # 停顿（换人说话）在标点之外再断一刀；碎行（「嗯」）并回上一行
    lines = split_by_pauses(lines, times, pauses or [])
    lines = merge_tiny(lines)
    # 逐行切出时间切片（后面裁首尾虚词、拆行都要跟着时间一起动）
    slices = slice_times(lines, times)
    lines, slices = clean_edges_ts(lines, slices)
    # 首行不许以标点开头（裁切后容易留半个逗号）
    while lines and lines[0] and lines[0][0] in "，、。！？；…":
        lines[0] = lines[0][1:]
        if slices:
            slices[0] = slices[0][1:]

    # 说话人语速：不同的人说话的快慢不同，字幕停留时间要跟着变
    line_cps = []
    for ln, ts_line in zip(lines, slices):
        d = max((ts_line[-1] - ts_line[0]) if len(ts_line) > 1 else 0.3, 0.3)
        line_cps.append(len(ln) / d)
    # 说得比阅读还快的行拆成两半，字幕才跟得上
    lines, slices, line_cps = split_fast_lines(lines, slices, line_cps)

    # 每行的时间：首尾字的时间 + 按语速算出的阅读下限
    res, prev_end = [], None
    for ln, ts_line, cp in zip(lines, slices, line_cps):
        if not ts_line:
            continue
        t0 = ts_line[0]
        t1 = ts_line[-1]
        if prev_end is not None:
            t0 = max(t0, prev_end + 0.02)
        # 阅读速度跟着说话人的语速走：慢的人字幕留久，快的人允许读快
        read_cps = min(max(cp, READ_CPS_SLOW), READ_CPS_FAST)
        need = len(ln) / read_cps
        end = max(t1 + 0.35, t0 + need)
        end = min(end, t0 + MAX_SEC, e0)
        if end < t0 + MIN_SEC:
            end = min(t0 + MIN_SEC, e0)
        res.append({"a": round(t0, 2), "b": round(end, 2), "t": ln})
        prev_end = end
    # 片尾只剩零点几秒的残句不挂上去（会闪一下）
    res = [c for c in res if c["b"] - c["a"] >= 0.6]
    # 题卡（黑底书法）上不挂字幕，否则两层字打架
    if card_end:
        res = [c for c in res if c["a"] >= card_end]
    return res


def _whisper_run(wav, pref, use_vad=True):
    cmd = [WHISPER_CLI, "-m", WHISPER_MODEL, "-f", wav, "-l", "zh",
           "-t", "6", "-ojf", "-of", pref]
    if use_vad:
        cmd[5:5] = ["--vad", "-vm", VAD_MODEL]
    subprocess.run(cmd, check=True, capture_output=True, timeout=900)
    return pref + ".json"


def _covered_seconds(js_path):
    """这个 whisper 结果覆盖了片段里的多少秒。"""
    try:
        j = json.load(open(js_path, encoding="utf-8"))
    except Exception:
        return 0.0
    tot = 0.0
    for s in j.get("transcription", []):
        tot += to_secs(s["timestamps"]["to"]) - to_secs(s["timestamps"]["from"])
    return tot


def run_whisper(src, start, duration, no, work=WORK):
    """对这一支的片段跑 whisper-cli，拿词级时间戳。

    **silero VAD 在老录音上会漏**：实测《东周列国》一段 78 秒的素材，
    VAD 只留下最后 4 秒（阈值降到 0.15 也一样），字幕就没了。
    所以 VAD 跑完后检查覆盖率，不足 30% 就**再跑一遍不带 VAD**的。
    """
    os.makedirs(work, exist_ok=True)
    wav = os.path.join(work, f"{no}.wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}",
                    "-t", f"{duration:.3f}", "-i", src,
                    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav],
                   check=True, timeout=180)
    pref = os.path.join(work, f"{no}")
    js = _whisper_run(wav, pref, use_vad=True)
    if _covered_seconds(js) < duration * 0.3:
        js = _whisper_run(wav, pref + ".novad", use_vad=False)
        os.replace(js, pref + ".json")
        js = pref + ".json"
    return js


def main():
    global MAX_CHARS
    ap = argparse.ArgumentParser(description="重建一支的贴着语音走的字幕 cue")
    ap.add_argument("--plan", required=True, help="计划 JSON（列表，每项有 no/source/start/duration）")
    ap.add_argument("--no", type=int, required=True)
    ap.add_argument("--asr-dir", required=True, help="云端 ASR 的 srt 目录（文件名=主体名.srt）")
    ap.add_argument("--src-dir", required=True, help="主体视频目录")
    ap.add_argument("--out", required=True)
    ap.add_argument("--whisper-json", default=None, help="已有的 whisper 结果，省��跑一遍")
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    ap.add_argument("--cards", default=CARDS_JSON, help="题卡区间表 {集名: 题卡结束秒}")
    args = ap.parse_args()

    # global 声明后这里是模块级重绑，split_lines() 调用时读到的就是新值
    MAX_CHARS = args.max_chars

    plan = json.load(open(args.plan, encoding="utf-8"))
    item = next(p for p in plan if p["no"] == args.no)
    name = item.get("source_name") or os.path.splitext(
        os.path.basename(item["source"]))[0]
    asr_srt = os.path.join(args.asr_dir, name + ".srt")
    if not os.path.exists(asr_srt):
        raise SystemExit(f"找不到 ASR 稿：{asr_srt}")
    src = item["source"]
    if not os.path.isabs(src):
        src = os.path.join(args.src_dir, src)
    s0, dur = float(item["start"]), float(item["duration"])

    wh = args.whisper_json
    if not wh or not os.path.exists(wh):
        wh = run_whisper(src, s0, dur, item["no"])
    cards = load_cards(args.cards) if hasattr(args, "cards") else load_cards()
    card_end = float(cards.get(item.get("source_name") or
                               os.path.splitext(os.path.basename(item["source"]))[0], 0.0))
    wav = os.path.join(WORK, f"{item['no']}.wav")
    pauses = detect_pauses(wav) if os.path.exists(wav) else []
    cues = build(asr_srt, s0, s0 + dur, wh, pauses=pauses, card_end=card_end)
    json.dump({str(args.no): cues}, open(args.out, "w", encoding="utf-8"),
              ensure_ascii=False)
    for c in cues:
        print(f"rel {c['a']-s0:6.2f}-{c['b']-s0:6.2f}  {c['t']}")
    print(f"→ {args.out}  {len(cues)} 条")


if __name__ == "__main__":
    main()
