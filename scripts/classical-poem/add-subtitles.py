"""给已合成的视频烧录字幕（moviepy 版，与 merge-video.js 的 ffmpeg 路线二选一）

产物目录走 config/paths.json：
    <videoRoot>/<YYYYMMDD>/<作品名>/temp/合并音视频.mp4        输入
    <videoRoot>/<YYYYMMDD>/<作品名>/<作品名>-成片-vN.mp4     成片（版本号递增）

用法：
    python3 scripts/classical-poem/add-subtitles.py --work 静夜思
    python3 scripts/classical-poem/add-subtitles.py --work 静夜思 --segments /path/to/segments.json
"""

import os
import sys

from moviepy import *

# skill 根：scripts/classical-poem/ -> scripts/ -> skill 根
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(SKILL_DIR, "config"))

import paths as P  # noqa: E402  (config/paths.py)

FONT_PATH = os.path.join(SKILL_DIR, "modes", "classical-poem", "assets", "MaShanZheng-Regular.ttf")


def load_segments(segments_file):
    """读分段定义（--segments / DVP_SEGMENTS / 内置示例）。"""
    import json

    with open(segments_file, "r", encoding="utf-8") as f:
        plan = json.load(f)
    segs = plan.get("segments") or []
    if not segs:
        raise ValueError(f"分段文件没有 segments 数组：{segments_file}")
    return plan, segs


def main():
    argv = sys.argv[1:]
    work = P.resolve_work(argv)
    segments_file = P.arg_value(argv, "segments") or os.environ.get("DVP_SEGMENTS")
    if not segments_file:
        segments_file = os.path.join(
            SKILL_DIR, "modes", "classical-poem", "assets", "segments.sample.json"
        )

    plan, segments = load_segments(segments_file)

    video_path = os.path.join(P.temp_dir(work), "合并音视频.mp4")
    output_dir = P.work_dir(work)
    version = P.next_version(work)
    output_path = os.path.join(output_dir, f"{work}-成片-v{version}.mp4")

    if not os.path.exists(video_path):
        raise FileNotFoundError(
            f"缺少待加字幕的视频：{video_path}\n先跑 merge-video.js 生成合并音视频.mp4。"
        )
    if not os.path.exists(FONT_PATH):
        raise FileNotFoundError(f"缺少字体文件：{FONT_PATH}")

    P.ensure_dir(output_dir)

    subtitles = [(s["text"], s["start"], s["end"]) for s in segments]

    video = VideoFileClip(video_path)

    subtitle_clips = []
    for text, start, end in subtitles:
        txt_clip = (
            TextClip(
                text=text,
                font=FONT_PATH,
                font_size=60,
                color="white",
                stroke_color="black",
                stroke_width=2,
                method="caption",
                size=(video.w, None),
                bg_color=None,
                transparent=True,
                horizontal_align="center",
            )
            .with_position(("center", video.h - 120))
            .with_start(start)
            .with_duration(end - start)
        )
        subtitle_clips.append(txt_clip)

    final = CompositeVideoClip([video] + subtitle_clips, size=video.size)
    final = final.with_audio(video.audio)

    final.write_videofile(
        output_path, codec="libx264", audio_codec="aac", fps=30, preset="fast"
    )

    print(f"已保存：{output_path}")


if __name__ == "__main__":
    main()
