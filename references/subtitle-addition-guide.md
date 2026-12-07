# 字幕添加指南

## 概述

本文档介绍如何将字幕添加到视频中。由于 ffmpeg 的 subtitles 滤镜可能不可用，推荐使用 Python + moviepy 来添加字幕。

## 字幕时间轴：按说话人语速自适应

字幕不是把语音切成等长的块就行——**不同的人说话的快慢不同**，字幕停留时间必须跟着变，
否则快的说话人字幕一闪而过（来不及读），慢的说话人字幕拖着不走（看着发闷）。
`modes/framed-video/scripts/cues_wordlevel.py` 的规则：

| 规则 | 做法 | 为什么 |
|---|---|---|
| 词级对齐 | whisper 词级时间戳 + 云端 ASR 文字做 difflib 对齐 | 文字准、时间准；直接用 ASR 自己的时间戳会偏一秒多 |
| 换人必断 | ffmpeg `silencedetect`（-33dB / 0.30s）找停顿，在停顿处再断一刀 | 两个人的话不能并成一行，看着像一个人一口气说完 |
| 语速自适应 | 每行的阅读速度取该行的实际语速，夹在 4.5–7.5 字/秒之间 | 慢的人字幕留久，快的人允许读快 |
| 读不完就拆行 | 一行的语速超过 7.5 字/秒（说得比阅读还快）时，在最接近中点的逗号处拆成两行 | 拆开后每行只需读一半的字，字幕才跟得上语音 |
| 下限与上限 | 单行至少 1.0 秒、最多 6.5 秒；片尾不足 0.6 秒的残句不挂 | 防止闪一下或拖太久 |
| 题卡区不挂 | 题卡（黑底书法）区间内的字幕整条去掉 | 两层字会打架 |
| 边角清理 | 首行去行首虚词、末行去行尾虚词；碎行（「嗯」「哦」）并回上一行 | 裁切后常留下半个词 |

**排片段时要避开题卡区**：片段起点落在题卡区间（每集开头 64–70 秒）里，整段都会被
"题卡区不挂"这条规则过滤掉，成片一条字幕都没有。做计划时把起点推到题卡结束之后。

## 方法 1：使用 Python + PIL + moviepy（推荐）

### 安装依赖

```bash
pip3 install --break-system-packages moviepy pillow
```

### 中文字幕渲染

由于 moviepy 的 TextClip 不支持系统中文字体，需要使用 PIL/Pillow 来渲染中文字幕：

```python
from PIL import Image, ImageDraw, ImageFont
from moviepy import VideoFileClip, ImageClip, CompositeVideoClip

def get_chinese_font(size=48):
    """获取中文字体"""
    font_paths = [
        '/System/Library/Fonts/PingFang.ttc',
        '/System/Library/Fonts/STHeiti Medium.ttc',
        '/System/Library/Fonts/Hiragino Sans GB.ttc',
    ]
    for font_path in font_paths:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except:
                continue
    return ImageFont.load_default()

def create_subtitle_image(text, width, height, font_size=48):
    """创建字幕图片"""
    img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = get_chinese_font(font_size)

    # 计算文字位置（底部居中）
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (width - text_width) // 2
    y = height - text_height - 30

    # 绘制黑色描边
    stroke_width = 3
    for dx in range(-stroke_width, stroke_width + 1):
        for dy in range(-stroke_width, stroke_width + 1):
            if dx != 0 or dy != 0:
                draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0, 255))

    # 绘制白色文字
    draw.text((x, y), text, font=font, fill=(255, 255, 255, 255))

    return img
```

### 创建字幕添加脚本

```python
#!/usr/bin/env python3
"""
添加字幕到视频 - 使用 moviepy 2.x
"""

import os
from moviepy import VideoFileClip, TextClip, CompositeVideoClip

def parse_srt(srt_file):
    """解析 SRT 字幕文件"""
    subtitles = []

    with open(srt_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # 分割字幕块
    blocks = content.strip().split('\n\n')

    for block in blocks:
        lines = block.strip().split('\n')
        if len(lines) >= 3:
            # 解析时间
            time_line = lines[1]
            start_str, end_str = time_line.split(' --> ')

            # 转换时间格式
            start_time = time_to_seconds(start_str.strip())
            end_time = time_to_seconds(end_str.strip())

            # 获取字幕文本
            text = '\n'.join(lines[2:])

            subtitles.append({
                'start': start_time,
                'end': end_time,
                'text': text
            })

    return subtitles

def time_to_seconds(time_str):
    """将 SRT 时间格式转换为秒数"""
    # 格式: 00:00:00,000
    time_str = time_str.replace(',', '.')
    parts = time_str.split(':')
    hours = int(parts[0])
    minutes = int(parts[1])
    seconds = float(parts[2])

    return hours * 3600 + minutes * 60 + seconds

def add_subtitles(video_file, srt_file, output_file):
    """添加字幕到视频"""
    print(f"正在加载视频: {video_file}")

    # 加载视频
    video = VideoFileClip(video_file)

    # 解析字幕
    print(f"正在解析字幕: {srt_file}")
    subtitles = parse_srt(srt_file)

    print(f"找到 {len(subtitles)} 条字幕")

    # 创建字幕剪辑
    subtitle_clips = []

    for i, sub in enumerate(subtitles):
        print(f"  创建字幕 {i+1}: {sub['text'][:20]}...")

        # 创建文字剪辑
        txt_clip = TextClip(
            text=sub['text'],
            font_size=24,
            color='white',
            font='Arial',
            stroke_color='black',
            stroke_width=2,
            method='caption',
            size=(video.w - 40, None)  # 宽度比视频窄一些
        )

        # 设置位置（底部居中）
        txt_clip = txt_clip.with_position(('center', 'bottom'))

        # 设置时间
        txt_clip = txt_clip.with_start(sub['start']).with_end(sub['end'])

        subtitle_clips.append(txt_clip)

    # 合成视频和字幕
    print("正在合成视频和字幕...")
    final_video = CompositeVideoClip([video] + subtitle_clips)

    # 导出视频
    print(f"正在导出视频: {output_file}")
    final_video.write_videofile(
        output_file,
        codec='libx264',
        audio_codec='aac',
        fps=24
    )

    print("✅ 字幕添加完成！")

    # 关闭视频
    video.close()
    final_video.close()

# 使用示例
if __name__ == "__main__":
    video_file = "input_video.mp4"
    srt_file = "subtitles.srt"
    output_file = "output_video_with_subtitles.mp4"

    add_subtitles(video_file, srt_file, output_file)
```

## 方法 2：使用 ffmpeg（需要编译支持）

### 检查 ffmpeg 是否支持字幕滤镜

```bash
ffmpeg -filters 2>&1 | grep -E "subtitles|drawtext|ass"
```

### 如果支持，使用以下命令

```bash
# 使用 SRT 字幕
ffmpeg -i input.mp4 -vf "subtitles=subtitles.srt" -c:a copy output.mp4

# 使用 ASS 字幕
ffmpeg -i input.mp4 -vf "ass=subtitles.ass" -c:a copy output.mp4

# 使用 drawtext 滤镜
ffmpeg -i input.mp4 -vf "drawtext=text='文字':fontsize=24:fontcolor=white:x=(w-text_w)/2:y=h-50" -c:a copy output.mp4
```

### 如果不支持，重新编译 ffmpeg

```bash
# macOS
brew reinstall ffmpeg --with-libass

# Ubuntu/Debian
sudo apt-get install ffmpeg libass-dev
```

## 方法 3：使用在线工具

### 推荐工具

1. **Kapwing** - https://www.kapwing.com/
   - 免费在线视频编辑器
   - 支持 SRT 字幕导入
   - 简单易用

2. **Clideo** - https://clideo.com/
   - 在线视频编辑工具
   - 支持字幕添加

3. **VEED** - https://veed.io/
   - 专业在线视频编辑器
   - 支持自动字幕生成

## SRT 字幕格式

### 基本格式

```srt
1
00:00:01,000 --> 00:00:04,000
这是第一段字幕

2
00:00:05,000 --> 00:00:08,000
这是第二段字幕
```

### 格式说明

- 序号：从 1 开始
- 时间格式：`HH:MM:SS,mmm --> HH:MM:SS,mmm`
- 字幕文本：可以是多行
- 块之间用空行分隔

## 常见问题

### Q1: moviepy 安装失败
**A**: 使用 `pip3 install --break-system-packages moviepy`

### Q2: 字幕位置不正确
**A**: 调整 `with_position` 参数，例如：
- `('center', 'bottom')` - 底部居中
- `('center', 'top')` - 顶部居中
- `('left', 'bottom')` - 左下角

### Q3: 字幕字体不支持中文
**A**: 使用系统支持的中文字体，例如：
- macOS: 'PingFang SC', 'Heiti SC'
- Windows: 'Microsoft YaHei', 'SimHei'
- Linux: 'Noto Sans CJK SC', 'WenQuanYi Micro Hei'

### Q4: 字幕时间不同步
**A**: 检查 SRT 文件中的时间格式是否正确，确保时间戳准确。

## 字幕同步最佳实践

### 1. 字幕时间与视频时长匹配

```python
# 视频时长：36秒
# 字幕时间必须在 0-36 秒范围内
subtitles = [
    {'start': 0, 'end': 1.5, 'text': '深夜十一点'},
    {'start': 1.5, 'end': 3, 'text': '程序员小王还在加班'},
    # ... 其他字幕
]
```

### 2. 字幕分段显示

```python
# 长字幕拆分成多个短字幕
# ❌ 错误：一行字幕太长
{'start': 0, 'end': 3, 'text': '深夜十一点，程序员小王还在加班'}

# ✅ 正确：拆分成两行
{'start': 0, 'end': 1.5, 'text': '深夜十一点'},
{'start': 1.5, 'end': 3, 'text': '程序员小王还在加班'},
```

### 3. 字幕宽度与视频宽度匹配

```python
# 视频宽度：576px
# 字体大小：36px
# 字幕宽度应小于 500px

# 检查字幕宽度
from PIL import Image, ImageDraw, ImageFont
font = ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc', 36)
img = Image.new('RGBA', (576, 1024), (0, 0, 0, 0))
draw = ImageDraw.Draw(img)
bbox = draw.textbbox((0, 0), '字幕文本', font=font)
width = bbox[2] - bbox[0]
# width 应小于 500px
```

### 4. 字幕样式设置

```python
# 字体大小：36px（适合 576px 宽度的视频）
# 描边宽度：2px
# 颜色：白色文字，黑色描边
# 位置：底部居中，距离底部 30px
```

## 更新日志

- 2026-08-11: 创建字幕添加指南
- 2026-08-11: 添加中文字幕渲染方法（使用 PIL）
- 2026-08-11: 添加字幕同步最佳实践
