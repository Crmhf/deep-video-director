#!/usr/bin/env python3
"""播客切片 → 短视频（三种版式）。

版式：
  audiogram  波形卡：深底 + 动态波形 + 字幕 + 归属角标（纯音频素材的通用版式）
  quote_card 金句卡：PIL 画的引文卡 + 归属行 + 字幕（单集里那句话能立住时用）
  caption    字幕卡：深底 + 居中大字（整集伴随版或密集观点段落）

字体统一用技能根目录的抖音美好体（font/DouyinSansBold-sans.ttf，OFL 1.1 可商用）。

**保音质**：只切/接时用 -c copy，需要加画面才重编码视频；音频全程用
`-c:a aac -b:a 192k -ar 48000`，最后一步编一次。

用法：
  python3 render_repurpose.py --kind audiogram --audio ep.wav --start 12 --duration 28 \
      --subtitles subs.ass --attribution "声动早咖啡 · 第 12 期" --out clip01.mp4
  python3 render_repurpose.py --kind quote_card --audio ep.wav --start 12 --duration 20 \
      --quote "真正决定成败的不是努力，而是方向" --speaker "老王" --out quote01.mp4
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parents[3]
FONT_PATH = SKILL_ROOT / "font" / "DouyinSansBold-sans.ttf"

BG = (17, 24, 39)        # #111827 深底
ACCENT = (127, 209, 255)  # #7FD1FF 波形强调色
WHITE = (255, 255, 255)
MUTED = (156, 163, 175)

# ffmpeg showwaves 的 colors 只认**颜色名**，不认 0x/# 十六进制
# （实测 0x7FD1FF 会被解析成绿色）。LightSkyBlue 实际渲成 (132,204,252)，
# 与本 skill 的强调色 #7FD1FF 相差 8 个 RGB 单位，视觉上等同。
WAVE_COLOR = "LightSkyBlue"


def font(size):
    if not os.path.exists(FONT_PATH):
        sys.exit(f"[render_repurpose] 找不到字体：{FONT_PATH}")
    return ImageFont.truetype(str(FONT_PATH), size)


def wrap_cn(text, fnt, max_width, draw):
    """中文按字符断行（没有空格可依）。"""
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        if draw.textlength(trial, font=fnt) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def esc(text):
    """转义 subtitles 滤镜里的特殊字符。"""
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "").replace("%", "\\%")


def make_quote_card(text, speaker, show, width, height):
    """金句卡 PNG。"""
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    safe_w = int(width * 0.86)

    qf = font(58)
    qf_small = font(38)
    sf = font(30)

    lines = wrap_cn(text, qf, safe_w, d)
    # 超过 3 行就缩字号
    if len(lines) > 3:
        qf = font(48)
        lines = wrap_cn(text, qf, safe_w, d)

    y = height // 2 - (len(lines) * 72) // 2 - 90
    d.text((int(width * 0.07), y), "「", font=font(80), fill=ACCENT)

    for i, line in enumerate(lines):
        d.text((int(width * 0.09), y + 95 + i * 72), line, font=qf, fill=WHITE)

    attr = f"—— {speaker}" if speaker else ""
    if attr:
        d.text((int(width * 0.09), y + 95 + len(lines) * 72 + 30), attr, font=qf_small, fill=MUTED)
    if show:
        d.text((int(width * 0.09), 70), show, font=sf, fill=MUTED)
    return img


def make_caption_card(text, speaker, show, width, height):
    """字幕卡 PNG：居中大字。"""
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    safe_w = int(width * 0.82)
    qf = font(62)
    lines = wrap_cn(text, qf, safe_w, d)
    if len(lines) > 3:
        qf = font(50)
        lines = wrap_cn(text, qf, safe_w, d)
    total_h = len(lines) * 78
    y = height // 2 - total_h // 2 - 40
    for i, line in enumerate(lines):
        w = d.textlength(line, font=qf)
        d.text(((width - w) / 2, y + i * 78), line, font=qf, fill=WHITE)
    if show:
        d.text((60, 70), show, font=font(30), fill=MUTED)
    if speaker:
        d.text((60, height - 110), f"—— {speaker}", font=font(30), fill=MUTED)
    return img


def render_audiogram(args):
    """波形卡：三步走。

    为什么不用 ffmpeg 的 overlay 叠波形：showwaves 的输出是 **BGRA**（带 alpha），
    一旦进 yuv 滤镜链，alpha 被丢掉、颜色也会失真（实测叠出来是黑色或绿色）。
    所以改成：
      1. ffmpeg showwaves → 透明 PNG 序列（颜色与 alpha 都正确）
      2. PIL 逐帧 alpha_composite 到深底上，顺手画归属角标
      3. ffmpeg 帧序列 + 音频 → 成片（字幕在这一步烧）
    """
    w, h = args.width, args.height
    wave_h = int(h * 0.09)
    wave_y = int(h * 0.42)
    fps = args.fps

    work = os.path.splitext(args.out)[0] + ".work"
    wave_dir = os.path.join(work, "wave")
    frame_dir = os.path.join(work, "frames")
    os.makedirs(wave_dir, exist_ok=True)
    os.makedirs(frame_dir, exist_ok=True)

    # 1) 波形帧
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-ss", str(args.start), "-t", str(args.duration), "-i", args.audio,
         "-filter_complex", f"[0:a]showwaves=s={w}x{wave_h}:mode=cline:"
                           f"colors={WAVE_COLOR}:scale=sqrt:r={fps}[w]",
         "-map", "[w]", os.path.join(wave_dir, "%05d.png")],
        check=True, capture_output=True, text=True)

    # 2) PIL 合成
    wave_files = sorted(os.listdir(wave_dir))
    if not wave_files:
        sys.exit("[render_repurpose] 波形帧生成失败")
    attr_font = font(args.attribution_size) if args.attribution else None
    #
    # 波形颜色**不采信 ffmpeg 的 colors**：实测 showwaves 的 colors 只认颜色名，
    # 且渲出来的颜色会随画布宽度变（300x80 是蓝的，1080x172 变成粉的）。
    # 所以这里只取 showwaves 的 **alpha 通道**当形状遮罩，颜色自己刷成强调色，
    # 结果才是确定的。
    for name in wave_files:
        raw = Image.open(os.path.join(wave_dir, name)).convert("RGBA")
        shape = Image.new("RGBA", raw.size, ACCENT + (255,))
        shape.putalpha(raw.getchannel("A"))
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        layer.paste(shape, (0, wave_y))
        canvas = Image.alpha_composite(Image.new("RGBA", (w, h), BG + (255,)), layer)
        if attr_font is not None:
            d = ImageDraw.Draw(canvas)
            d.text((60, 80), args.attribution, font=attr_font, fill=WHITE + (255,))
        canvas.convert("RGB").save(os.path.join(frame_dir, name))

    # 3) 帧序列 + 音频 → 成片
    filters = []
    chain = "[0:v]"
    if args.subtitles:
        filters.append(f"[0:v]subtitles='{esc(os.path.abspath(args.subtitles))}'[v]")
        chain = "[v]"
    else:
        filters.append("[0:v]null[v]")

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-framerate", str(fps), "-i", os.path.join(frame_dir, "%05d.png"),
           "-ss", str(args.start), "-t", str(args.duration), "-i", args.audio,
           "-filter_complex", ";".join(filters),
           "-map", "[v]", "-map", "1:a",
           "-c:v", "libx264", "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-r", str(fps),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-shortest", "-movflags", "+faststart", args.out]
    return cmd


def render_card(args, card_path):
    """金句卡 / 字幕卡：PNG 铺满 + 音频 + 字幕。"""
    filters = []
    chain = "[0:v]"
    if args.subtitles:
        filters.append(f"[0:v]subtitles='{esc(os.path.abspath(args.subtitles))}'[v]")
        chain = "[v]"
    else:
        filters.append("[0:v]null[v]")

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-loop", "1", "-i", card_path,
           "-ss", str(args.start), "-t", str(args.duration), "-i", args.audio,
           "-filter_complex", ";".join(filters),
           "-map", "[v]", "-map", "1:a",
           "-c:v", "libx264", "-crf", str(args.crf), "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-shortest", "-movflags", "+faststart", args.out]
    return cmd


def main():
    ap = argparse.ArgumentParser(description="渲染播客再利用短视频")
    ap.add_argument("--kind", choices=["audiogram", "quote_card", "caption"], required=True)
    ap.add_argument("--audio", required=True, help="源音频（整集）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--subtitles", default=None, help="切片时间轴的 ASS（从 0 开始）")
    ap.add_argument("--attribution", default=None, help="节目名 / 讲者名角标")
    ap.add_argument("--attribution-size", type=int, default=36)
    ap.add_argument("--quote", default=None, help="金句正文（quote_card）")
    ap.add_argument("--caption-text", default=None, help="卡片正文（caption）")
    ap.add_argument("--speaker", default=None)
    ap.add_argument("--show", default=None, help="节目名 / 单集标题")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--crf", type=int, default=23)
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    if not os.path.exists(args.audio):
        sys.exit(f"[render_repurpose] 找不到音频：{args.audio}")
    if args.kind == "quote_card" and not args.quote:
        sys.exit("[render_repurpose] quote_card 需要 --quote")
    if args.kind == "caption" and not args.caption_text:
        sys.exit("[render_repurpose] caption 需要 --caption-text")

    if args.kind == "audiogram":
        cmd = render_audiogram(args)
    else:
        text = args.quote or args.caption_text
        card = make_quote_card(text, args.speaker, args.show, args.width, args.height) \
            if args.kind == "quote_card" else \
            make_caption_card(text, args.speaker, args.show, args.width, args.height)
        card_path = os.path.splitext(args.out)[0] + ".card.png"
        card.save(card_path)
        cmd = render_card(args, card_path)

    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"[render_repurpose] ffmpeg 失败：\n{r.stderr[-2000:]}")

    size = os.path.getsize(args.out)
    print(f"[render_repurpose] 写出 {args.out}（{args.kind}，{size / 1024 / 1024:.1f} MB，"
          f"{args.duration:.1f}s）")


if __name__ == "__main__":
    main()
