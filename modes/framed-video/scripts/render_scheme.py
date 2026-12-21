#!/usr/bin/env python3
"""按「方案」（scheme）渲染装框视频。

方案 = 版式（layout）+ 文案规则 + 字幕样式 + BGM + 画面处理，
定义在 `modes/framed-video/schemes/<id>.json`；本脚本按方案出片。

方案里的字段全部可以覆盖：
  --title / --subtitle 覆盖单支的标题与副标题
  --cues  指定字幕 cue JSON（由 cues_wordlevel.py 产出）
  --bgm   指定背景音乐（不给就从方案的 bgm.dir 里挑）

用法：
  python3 render_scheme.py --scheme ../schemes/H1-国产历史剧.json \\
      --plan <plan.json> --no 108 --outdir <输出目录> \\
      [--cues cues.json] [--bgm <mp3>] [--title "..."]
"""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
SCRIPTS = os.path.join(SKILL, "modes", "framed-video", "scripts")
WORK = "/tmp/fv_scheme"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fv = load("_fv_common", os.path.join(SCRIPTS, "_fv_common.py"))
rv = load("render_framed_video", os.path.join(SCRIPTS, "render_framed_video.py"))


def fmt_srt(ms):
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# 台词字幕里要抹掉的标点（书名号《》留着）
PUNCT = "，。！？；…、,.!?;:~“”‘’「」『』（）()【】\"'"


def strip_punctuation(text):
    """台词字幕不带标点。

    标点一律换成空格：句与句之间要有间隔（「对对对 嗯」是两个人的话，
    直接删掉逗号会粘成「对对对嗯」），行首行尾的空格去掉。
    """
    out = "".join(" " if ch in PUNCT else ch for ch in text)
    return " ".join(out.split())


def write_srt(cues, base, path, no_punct=False):
    """cue 用绝对时间，写 srt 时减掉片段起点（ffmpeg 的 subtitles 作用在 -ss 之后的流上）。"""
    n = 0
    with open(path, "w", encoding="utf-8") as f:
        for c in cues:
            txt = (c.get("t") or "").strip()
            if no_punct:
                txt = strip_punctuation(txt)
            if not txt:
                continue
            a = max(0.0, float(c["a"]) - base)
            b = max(a + 0.4, float(c["b"]) - base)
            n += 1
            f.write(f"{n}\n{fmt_srt(int(a*1000))} --> {fmt_srt(int(b*1000))}\n{txt}\n\n")
    return n


def bottom_texts(item, order, tag_prefix=""):
    """按方案的 bottom_order 拼下区：note（贴上缘）+ credit（贴下缘）。

    order 里除最后一项外的都进 note，最后一项进 credit。
    tag_prefix：方案给了 text.tags_prefix（如 "#"）时，标签统一带这个前缀；
    不给则保持原行为（去掉标签自带的 #）。
    """
    tags = " ".join(tag_prefix + t.lstrip("#") for t in item.get("tags", []))
    parts = {"tags": tags, "detail": item.get("detail", ""),
             "source": item.get("source_line", "")}
    note_bits, credit_bits = [], []
    for key in order:
        val = parts.get(key, "")
        if not val:
            continue
        (credit_bits if key == order[-1] else note_bits).append(val)
    return "\n\n".join(note_bits), "\n".join(credit_bits)


def draw_bottom_rows(layer, geo, blocks, rows, contents, cw, ch,
                     valign="bottom"):
    """下区若干行。

    rows = [{"key": {"align": .., "x_pct": .., "width_pct": ..}}, ...]
      —— 每一行是一组「内容键 → 摆法」，一行可以放多个块（标签 + 出处）。
    contents = {"tags": "…", "source": "…"}
    valign = "top"：贴在下区**上缘**（也就是紧挨主体视频下方）；
             "bottom"：贴在下区下缘。行内按 align 对齐、同排基线一致。
    """
    style = next((b for b in blocks if b["role"] == "credit"), None)
    if style is None:
        return
    by0 = geo["subject_y"] + geo["subject_h"]
    by1 = geo["canvas"][1]
    line_gap = round(style.get("line_gap_pct", 0.8) / 100.0 * ch)
    prepared = []
    for row in rows:
        items = []
        for key, place in row.items():
            txt = contents.get(key, "")
            if not txt:
                continue
            blk = dict(style)
            blk["max_width_pct"] = place.get("width_pct", 88)
            lines = fv.block_lines(blk, txt, cw, ch)
            if not lines:
                continue
            h = (sum(l["ink"][3] - l["ink"][1] for l in lines)
                 + line_gap * (len(lines) - 1))
            items.append({"lines": lines, "h": h,
                          "align": place.get("align", "left"),
                          "x_pct": place.get("x_pct", 6)})
        if items:
            prepared.append(items)
    if not prepared:
        return
    total = sum(max(it["h"] for it in r) for r in prepared) \
        + line_gap * (len(prepared) - 1)
    if valign == "top":
        pad = round(1.2 / 100.0 * ch)        # 与 note 块的上边距一致
        y = by0 + pad
    else:
        pad = round(style.get("pad_pct", 1.8) / 100.0 * ch)
        y = by1 - pad - total
    for items in prepared:
        row_h = max(it["h"] for it in items)
        for it in items:
            anchor = round(it["x_pct"] / 100.0 * cw)
            yy = y + (row_h - it["h"])        # 底对齐 → 同排基线一致
            for ln in it["lines"]:
                ink = ln["ink"]
                x = rv.place_x(it["align"], anchor, ink)
                fv.composite(layer, ln["sprite"], x, yy - ink[1])
                yy += (ink[3] - ink[1]) + line_gap
        y += row_h + line_gap


def pick_bgm(scheme, outdir):
    """方案给了目录就挑一首（够长、无人声优先）；已挑好就用 --bgm。"""
    bgm = scheme.get("bgm") or {}
    d = bgm.get("dir")
    if not d or not os.path.isdir(d):
        return None
    need = bgm.get("min_seconds", 120)
    for name in sorted(os.listdir(d)):
        if not name.lower().endswith((".mp3", ".m4a", ".wav")):
            continue
        p = os.path.join(d, name)
        try:
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", p], capture_output=True, text=True, timeout=30)
            dur = float(out.stdout.strip())
        except Exception:
            continue
        if dur >= need:
            return p
    return None


def apply_font_override(scheme):
    """方案指定 font_file 时，上下区文字全部用这个字体文件（字幕字体由 subtitles.style 管）。

    不指定就沿用 layouts.json 的 serif / sans 候选，保持已有方案不变。
    """
    p = scheme.get("font_file")
    if not p or not os.path.exists(p):
        if p:
            print(f"  ! 方案指定的字体不存在，沿用默认黑体：{p}")
        return None
    from PIL import ImageFont

    def _load(role, size_px, _p=p):
        return ImageFont.truetype(_p, size_px)

    fv.load_font = _load
    return p


def render_one(item, scheme, outdir, cues=None, bgm=None, title=None,
               subtitle=None, work=WORK):
    from PIL import Image
    apply_font_override(scheme)
    no = item["no"]
    out_path = os.path.join(outdir, f"{no}.mp4")
    src = item["source"]
    if not os.path.isabs(src):
        src = os.path.join(scheme.get("src_dir", "."), src)
    if not os.path.exists(src):
        raise SystemExit(f"缺主体视频 {src}")
    os.makedirs(work, exist_ok=True)

    canvas = scheme.get("canvas") or {}
    cw = int(canvas.get("width", 1080))
    ch = int(canvas.get("height", 1920))
    fps = int(canvas.get("fps", 25))
    dur = float(item["duration"])
    base = float(item["start"])

    layout = fv.get_layout(scheme["layout"])
    info = rv.probe(src)
    aspect = fv.resolve_aspect((scheme.get("subject") or {}).get("aspect", "auto"),
                                info["width"], info["height"])
    geo = fv.compute_geometry(cw, ch, aspect, float(layout.get("top_ratio", 0.5)))
    blocks = rv.active_blocks(layout, {"text": {
        "title": title or item.get("title", ""),
        "subtitle": subtitle or item.get("subtitle", ""),
        "note": item.get("detail", ""),
        "credit": item.get("source_line", "")}})

    # 文字层：上区（标题+黄字）与下区
    text_rule = scheme.get("text") or {}
    bottom_rows = text_rule.get("bottom_rows")     # 下缘若干行（每行可放多块）
    order = text_rule.get("bottom_order", ["tags", "detail", "source"])
    if bottom_rows:
        # 下区只放方案指定的几行，详解段落不出现
        note, credit = "", ""
    else:
        note, credit = bottom_texts(item, order, text_rule.get("tags_prefix", ""))
    text_spec = {"text": {"title": title or item.get("title", ""),
                          "subtitle": subtitle or item.get("subtitle", ""),
                          "note": note, "credit": credit}}
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rv.render_band(layer, blocks, text_spec, geo, "top",
                   (layout.get("band_stack") or {}).get("top", {}))
    rv.render_band(layer, blocks, text_spec, geo, "bottom",
                   (layout.get("band_stack") or {}).get("bottom", {}))

    if bottom_rows:
        contents = {"tags": " ".join(text_rule.get("tags_prefix", "")
                                     + t.lstrip("#") for t in item.get("tags", [])),
                    "source": item.get("source_line", ""),
                    "detail": item.get("detail", "")}
        draw_bottom_rows(layer, geo, blocks, bottom_rows, contents, cw, ch,
                         valign=text_rule.get("bottom_valign", "bottom"))

    # 详解段落的行数上限（方案定死的，改稿而不是压字号）
    max_lines = text_rule.get("detail_max_lines")
    if max_lines and note:
        n = len(fv.block_lines(
            next(b for b in blocks if b["role"] == "note"), note, cw, ch))
        if n > max_lines:
            raise SystemExit(f"详解段落排了 {n} 行，超过方案上限 {max_lines} 行："
                             f"请浓缩文案（不要压字号）")

    text_png = os.path.join(work, f"{no}.文字层.png")
    layer.save(text_png)

    # 字幕
    srt_path, ncue = None, 0
    if cues:
        srt_path = os.path.join(work, f"{no}.srt")
        ncue = write_srt(cues, base, srt_path,
                         no_punct=(scheme.get("subtitles") or {}).get(
                             "strip_punctuation", False))
        if ncue == 0:
            os.remove(srt_path)
            srt_path = None

    spec = {
        "work": scheme.get("id", "scheme"),
        "layout": scheme["layout"],
        "canvas": {"ratio": "9:16", "width": cw, "height": ch, "fps": fps},
        "duration": dur,
        "subject": {"path": src, "aspect": (scheme.get("subject") or {}).get("aspect", "auto"),
                    "fit": (scheme.get("subject") or {}).get("fit", "cover"),
                    "start": base, "keep_audio": True, "audio_volume": 1.0,
                    "delogo": (scheme.get("subject") or {}).get("delogo")},
        "text": text_spec["text"],
        "subtitles": ({"path": srt_path,
                       "force_style": (scheme.get("subtitles") or {}).get("style")}
                      if srt_path else {}),
        "bgm": ({"path": bgm, "volume": (scheme.get("bgm") or {}).get("volume", 0.05)}
                if bgm else {}),
        "fade": scheme.get("fade", {"video_in": 0.4, "video_out": 0.6,
                                     "audio_in": 0.4, "audio_out": 0.6}),
        "text_fade": scheme.get("text_fade", {"start": 0.3, "duration": 0.6}),
        # 编码参数:方案可覆盖 crf / preset(批量出片用 crf 26 + veryfast 压体积)
        "enc": scheme.get("enc", {}),
        "overrides": {},
        "output": out_path,
    }
    band = dict(layout.get("band") or {})
    band_png = None
    if band.get("style", "solid") != "blur":
        band_png = os.path.join(work, f"{no}.底图.png")
        fv.render_band_background(band, cw, ch, geo).save(band_png)

    cmd = rv.build_command(spec, geo, cw, ch, fps, dur, src, info["has_audio"],
                            band_png, text_png, out_path)
    # 主体原声也要淡入淡出（技能的 build_command 只给 BGM 加了淡入淡出）：
    # 台词突然开/断会很难听，循环播放时接缝也顺。
    # 用 scheme 的 fade.subject_audio_in / subject_audio_out（秒，默认 0 = 不动原声）。
    # 不能直接复用 fade.audio_in：那是 BGM 的淡入时长（常为 1 秒），
    # 套到原声上会把第一个字吃掉。
    fade = scheme.get("fade") or {}
    ain = float(fade.get("subject_audio_in", 0))
    aout = float(fade.get("subject_audio_out", 0))
    if ain > 0 or aout > 0:
        af = []
        if ain > 0:
            af.append(f"afade=t=in:st=0:d={ain}")
        if aout > 0:
            af.append(f"afade=t=out:st={max(0.0, dur - aout):.3f}:d={aout}")
        # 注意：filter_complex 的**值**里不含 "filter_complex" 字样，
        # 判断条件必须写成 `c == cmd[idx+1]`，用 `"filter_complex" in c` 永远是 False。
        key = "-filter_complex"
        if key in cmd:
            i = cmd.index(key) + 1
            cmd[i] = cmd[i].replace(
                "[0:a]aresample=44100,volume=",
                "[0:a]aresample=44100," + ",".join(af) + ",volume=")
    # 提速（只改算法不改观感）：F1 的 gblur 在全画布上极慢，先降到 1/4 尺寸模糊再放大。
    # 背景只是一层模糊底，sigma 同比例缩小，观感一致；画布尺寸不同都按 1/4 处理。
    key = "-filter_complex"
    if key in cmd:
        i = cmd.index(key) + 1
        g = cmd[i]
        m = re.search(r"scale=(\d+):(\d+):force_original_aspect_ratio=increase,"
                      r"crop=\d+:\d+,gblur=sigma=([0-9.]+)", g)
        if m:
            w, h, sig = int(m.group(1)), int(m.group(2)), float(m.group(3))
            small = (f"scale={max(2, w // 4)}:{max(2, h // 4)}:"
                     f"force_original_aspect_ratio=increase,"
                     f"crop={max(2, w // 4)}:{max(2, h // 4)},"
                     f"gblur=sigma={sig / 4:.2f},scale={w}:{h}")
            g = g[:m.start()] + small + g[m.end():]
            cmd[i] = g
    # 编码参数:方案里的 enc.crf / enc.preset 优先,没给才用原来的 crf 20 + veryfast
    _enc = scheme.get("enc") or {}
    if "-preset" in cmd and "preset" not in _enc:
        cmd[cmd.index("-preset") + 1] = "veryfast"
    if "-crf" in cmd and "crf" not in _enc:
        cmd[cmd.index("-crf") + 1] = "20"
    cmd += ["-threads", "4"]

    t0 = time.time()
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stderr[-3000:])
        raise SystemExit("ffmpeg 失败")
    for p in (text_png, band_png, srt_path):
        if p and os.path.exists(p):
            os.remove(p)
    print(f"✓ {no}.mp4  {os.path.getsize(out_path)/1e6:.1f}MB  {time.time()-t0:.0f}s  "
          f"字幕 {ncue} 条  BGM {os.path.basename(bgm) if bgm else '无'}")
    return out_path


def main():
    ap = argparse.ArgumentParser(description="按方案渲染装框视频")
    ap.add_argument("--scheme", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--no", type=int, required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--cues", default=None)
    ap.add_argument("--bgm", default=None)
    ap.add_argument("--bgm-volume", type=float, default=None,
                    help="覆盖方案的 bgm.volume（按片段原声响度逐支算出来的增益）")
    ap.add_argument("--title", default=None)
    ap.add_argument("--subtitle", default=None)
    ap.add_argument("--src-dir", default=None)
    args = ap.parse_args()

    scheme = json.load(open(args.scheme, encoding="utf-8"))
    if args.bgm_volume is not None:
        scheme.setdefault("bgm", {})["volume"] = args.bgm_volume
    if args.src_dir:
        scheme["src_dir"] = args.src_dir
    plan = json.load(open(args.plan, encoding="utf-8"))
    item = next(p for p in plan if p["no"] == args.no)

    cues = None
    if args.cues and os.path.exists(args.cues):
        d = json.load(open(args.cues, encoding="utf-8"))
        cues = d.get(str(args.no), d.get(args.no))
    bgm = args.bgm or pick_bgm(scheme, args.outdir)

    os.makedirs(args.outdir, exist_ok=True)
    render_one(item, scheme, args.outdir, cues=cues, bgm=bgm, title=args.title,
               subtitle=args.subtitle)


if __name__ == "__main__":
    main()
