# 视频合并指南

## 概述

视频合并是将分段视频、旁白音频、背景音乐和字幕融合成一个完整视频的最终步骤。使用 FFmpeg 进行专业的视频处理和合并。

## 前置条件

- **FFmpeg**: 确保已安装 FFmpeg
- **输入文件**（命名以[视频创建完整流程](video-creation-workflow.md)的统一规范为准；本指南示例沿用旧名仅作演示）:
  - 分段视频: `分段01.mp4`, `分段02.mp4`, ...
  - 旁白音频: `分段01-旁白.wav`, `分段02-旁白.wav`, ...
  - 背景音乐: `背景音乐.mp3`
  - 字幕文件: `字幕.srt` (可选)

## 合并流程

### 1. 合并分段视频

```bash
# 创建文件列表
echo "file '分段01.mp4'" > filelist.txt
echo "file '分段02.mp4'" >> filelist.txt
echo "file '分段03.mp4'" >> filelist.txt

# 合并视频
ffmpeg -f concat -safe 0 -i filelist.txt -c copy 合并视频.mp4
```

### 2. 合并旁白音频

```bash
# 合并多个音频文件
ffmpeg -i "分段01-旁白.wav" -i "分段02-旁白.wav" -i "分段03-旁白.wav" \
  -filter_complex "[0:a][1:a][2:a]concat=n=3:v=0:a=1[outa]" \
  -map "[outa]" 合并旁白.wav
```

### 3. 混合背景音乐和旁白

```bash
# 背景音乐音量调整为 20%，旁白音量保持 100%
ffmpeg -i 合并旁白.wav -i 背景音乐.mp3 \
  -filter_complex "[0:a]volume=1.0[voice];[1:a]volume=0.2[music];[voice][music]amix=inputs=2:duration=longest[out]" \
  -map "[out]" 混合音频.wav
```

### 4. 添加字幕

```bash
# 硬字幕（烧录到视频）
ffmpeg -i 合并视频.mp4 -vf "subtitles=字幕.srt:force_style='FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2'" -c:a copy 带字幕视频.mp4

# 软字幕（可关闭）
ffmpeg -i 合并视频.mp4 -i 字幕.srt -c copy -c:s mov_text 带软字幕视频.mp4
```

### 5. 最终合并

```bash
# 将视频和混合音频合并
ffmpeg -i 合并视频.mp4 -i 混合音频.wav \
  -c:v copy -c:a aac -b:a 192k \
  -map 0:v:0 -map 1:a:0 \
  最终视频.mp4
```

## 节拍拼接（Cinematic Drama）

Cinematic Drama 的每个剧情节拍由 3 个 5 秒分段分别生成，交付时先把同节拍的分段拼接回节拍，再按叙事顺序排列节拍：

1. **按段序拼接同一节拍的分段**（分段已按统一命名落盘，如 `节拍03-段1.mp4`、`节拍03-段2.mp4`、`节拍03-段3.mp4`）：

```bash
# 生成该节拍的 filelist（按段序）
ls "$WORK"/节拍03-段*.mp4 | sort > "$WORK/节拍03-filelist.txt"
ffmpeg -f concat -safe 0 -i "$WORK/节拍03-filelist.txt" -c copy "$WORK/节拍03.mp4"
```

2. **按叙事顺序拼接全部节拍**：

```bash
ls "$WORK"/节拍*.mp4 | grep -v "节拍..-段" | sort > "$WORK/节拍-filelist.txt"
ffmpeg -f concat -safe 0 -i "$WORK/节拍-filelist.txt" -c copy "$WORK/merged_video.mp4"
```

3. **对白与音效按分段时间轴对齐**：同节拍 3 段的对白音频按段序 concat 后再与节拍视频对齐；多角色对白来自 mimo 按角色音色生成的独立音频文件。

注意：同节拍分段必须在各自生成完成后按顺序拼接，不要先混入其他节拍；跨节拍硬切即可，不需要额外转场。

## 完整合并脚本

```bash
#!/bin/bash

# 视频合并脚本
# 用法: ./merge-video.sh <作品名>
#
# 目录约定（与 config/paths.js / config/paths.py 一致）：
#   <videoRoot>/<YYYYMMDD>/<作品名>/temp/videos/    分段视频
#   <videoRoot>/<YYYYMMDD>/<作品名>/temp/audio/     旁白 + 背景音乐
#   <videoRoot>/<YYYYMMDD>/<作品名>/temp/subtitles/ 字幕.srt
#   <videoRoot>/<YYYYMMDD>/<作品名>/temp/            合并中间产物
#   <videoRoot>/<YYYYMMDD>/<作品名>/                成片（版本号递增）
#
# videoRoot 取自 config/paths.json；这里用 node 读出来，避免两处各写一份。

set -e

WORK_NAME="${1:?请传入作品名}"
VIDEO_ROOT="$(node -p "require('./config/paths.json').videoRoot")"
DATE_DIR="$VIDEO_ROOT/$(date +%Y%m%d)"
WORK_DIR="$DATE_DIR/$WORK_NAME"
TEMP_DIR="$WORK_DIR/temp"
OUTPUT_DIR="$WORK_DIR"

mkdir -p "$TEMP_DIR" "$TEMP_DIR/subtitles" "$OUTPUT_DIR"

# 步骤 1: 合并分段视频
echo "步骤 1: 合并分段视频..."
ls "$TEMP_DIR"/videos/分段*.mp4 | sort | sed 's/^/file /' > "$TEMP_DIR/video-list.txt"
ffmpeg -f concat -safe 0 -i "$TEMP_DIR/video-list.txt" -c copy "$TEMP_DIR/合并视频.mp4"

# 步骤 2: 合并旁白音频
echo "步骤 2: 合并旁白音频..."
AUDIO_FILES=$(ls "$TEMP_DIR"/audio/分段*-旁白.wav | sort | tr '\n' '|' | sed 's/|$//')
ffmpeg -i "concat:$AUDIO_FILES" -c copy "$TEMP_DIR/合并旁白.wav"

# 步骤 3: 混合背景音乐和旁白
echo "步骤 3: 混合背景音乐和旁白..."
ffmpeg -i "$TEMP_DIR/合并旁白.wav" -i "$TEMP_DIR/audio/背景音乐.mp3" \
  -filter_complex "[0:a]volume=1.0[voice];[1:a]aloop=loop=-1:size=2e+09,volume=0.2[music];[voice][music]amix=inputs=2:duration=longest[out]" \
  -map "[out]" "$TEMP_DIR/混合音频.wav"

# 步骤 4: 合并音视频
echo "步骤 4: 合并音视频..."
ffmpeg -i "$TEMP_DIR/合并视频.mp4" -i "$TEMP_DIR/混合音频.wav" \
  -c:v copy -c:a aac -b:a 192k -ar 44100 -ac 2 -shortest "$TEMP_DIR/合并音视频.mp4"

# 步骤 5: 烧录字幕并出片（构建版本号递增，不覆盖旧版本）
echo "步骤 5: 烧录字幕并出片..."
BUILD_N=$(( $(ls "$OUTPUT_DIR"/${WORK_NAME}-成片-*.mp4 2>/dev/null | wc -l) + 1 ))
OUTPUT_FILE="${WORK_NAME}-成片-v${BUILD_N}.mp4"
ffmpeg -i "$TEMP_DIR/合并音视频.mp4" \
  -vf "subtitles=$TEMP_DIR/subtitles/字幕.srt:charenc=UTF-8" \
  -c:v libx264 -preset fast -crf 20 -c:a copy -r 30 \
  "$OUTPUT_DIR/$OUTPUT_FILE"

echo "✅ 视频合并完成: $OUTPUT_DIR/$OUTPUT_FILE"
```

> 中间产物的文件名（`合并视频.mp4` / `合并旁白.wav` / `混合音频.wav` / `合并音视频.mp4` / `video-list.txt`）与 `scripts/classical-poem/merge-video.js` 保持一致，两条路线可以互相接手。

## FFmpeg 参数说明

### 视频参数

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| `-c:v` | 视频编码器 | `copy` (无重编码) 或 `libx264` |
| `-b:v` | 视频比特率 | `2M` ~ `5M` |
| `-r` | 帧率 | `24` 或 `30` |
| `-s` | 分辨率 | `1920x1080` 或 `1280x720` |

### 音频参数

| 参数 | 说明 | 推荐值 |
|------|------|--------|
| `-c:a` | 音频编码器 | `aac` |
| `-b:a` | 音频比特率 | `128k` ~ `192k` |
| `-ar` | 采样率 | `44100` 或 `48000` |

### 字幕参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `FontSize` | 字体大小 | `24` |
| `PrimaryColour` | 字体颜色 | `&H00FFFFFF` (白色) |
| `OutlineColour` | 描边颜色 | `&H00000000` (黑色) |
| `Outline` | 描边宽度 | `2` |
| `MarginV` | 距底边距离 | `120`（偏中）/ `50`（偏下）/ `10`（电影感贴近底） |

### 字幕位置（推荐值）

按作品类型选择合适的字幕位置：

| 场景 | MarginV | 适用风格 |
|------|---------|---------|
| 偏中间 | `120` | Storytime Animation / 知识解说（避免遮挡主体） |
| 偏下方 | `50` | 普通电影感（舒适） |
| **电影感贴近底** | `10` | Cinematic Drama（参考影院字幕位置） |

**已验证的电影感字幕配置（Cinematic Drama / 16:9 横版推荐）：**

```bash
ffmpeg -i merged_video.mp4 \
  -vf "subtitles=字幕.srt:force_style='FontSize=22,FontName=Noto Sans CJK SC,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=1,BackColour=&H80000000,Shadow=0,Alignment=2,MarginV=10'" \
  -c:v libx264 -preset fast -crf 20 \
  video_with_subs.mp4
```

**参数说明：**
- `FontSize=22` - 精致字号（比默认 24 略小）
- `BorderStyle=3` - 带半透明背景框（比纯描边更精致）
- `BackColour=&H80000000` - 50% 透明黑色背景
- `Outline=1` - 细描边（1px）
- `Shadow=0` - 无阴影（边框已足够）
- `Alignment=2` - 底部居中
- `MarginV=10` - 距底边 10 像素（约 1% 屏幕高度，不贴底有呼吸空间）

## 字幕文件格式

### SRT 格式

```srt
1
00:00:01,000 --> 00:00:04,000
这是第一段字幕

2
00:00:05,000 --> 00:00:08,000
这是第二段字幕

3
00:00:09,000 --> 00:00:12,000
这是第三段字幕
```

### ASS 格式

```ass
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,24,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Default,,0,0,0,,这是第一段字幕
Dialogue: 0,0:00:05.00,0:00:08.00,Default,,0,0,0,,这是第二段字幕
```

## 常见问题

### 问题 1：音视频不同步
- **解决方案**: 确保所有片段的帧率一致，使用 `-r` 参数统一帧率

### 问题 2：音量不平衡
- **解决方案**: 调整 `volume` 滤镜的值，旁白通常比背景音乐高 6-12dB

### 问题 3：字幕位置不正确
- **解决方案**: 调整 `MarginV` 参数控制字幕垂直位置

### 问题 4：视频质量下降
- **解决方案**: 使用 `-c:v copy` 避免重编码，或使用高质量编码参数

### 问题 5：文件过大
- **解决方案**: 调整 `-b:v` 视频比特率，或使用更高效的编码器如 `libx265`