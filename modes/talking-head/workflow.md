# Talking-Head（真人口播成片）

## 核心目标

把一支**已经录好的真人口播素材**（手机 / 摄像头 / 采访机录的说话人画面）做成一支可直接发布的短视频：转写 → 分段 → 静音跳切 → 画面增强 → 逐词字幕 → 可选叠加图 → 配乐 → 编码 → 交付。

本 Mode 的产出是**剪輯与包装后的真人口播成片**，不是 AI 生成的人物影像、不是纯旁白动画，也不是图文视频。

移植自开源项目 [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) 的 `talking-head` pipeline（`pipeline_defs/talking-head.yaml` 与 `skills/pipelines/talking-head/`），按本 skill 的模型栈、字体与本地工具链改写。

## 与其它 Mode 的边界

| 内容 | 归属 |
| --- | --- |
| 用户提供的真人口播素材 → 转写 → 跳切 → 字幕 → 增强 | **本 Mode** |
| 纯横屏/1:1 素材加上下包装，不重剪 | Framed-Video |
| 一段文案配现成素材库视频 + 文字 | Stock-Footage-Video |
| 旁白驱动、逐句配画面（没有真人素材） | Animated Explainer |
| 音频播客 → 多条短视频 / 金句卡 / 整集伴随版 | Podcast-Repurpose |

用户说「我录的口播」「这段我出镜的视频」「真人口播」「把这段采访剪出来」时路由到本 Mode。

**与 Podcast-Repurpose 的分界**：本 Mode 是**单人口播或已有视频画面**的成片；Podcast-Repurpose 是**播客音频**的多产物再利用（多条切片 + 金句卡 + 整集伴随）。素材是纯音频 → 走 Podcast-Repurpose。

## 必须读取

开始前完整读取：

- [字幕规范](caption-guide.md)（逐词字幕样式、断行规则、安全区）
- 主 skill 的 [字幕添加指南](../../references/subtitle-addition-guide.md)
- 主 skill 的 [字幕设计指南](../../references/subtitle-design-guide.md)
- 主 skill 的 [执行 API 参考](../../tools/douzimi-api.md)（转写与图片调用）
- 主 skill 的 [背景音乐指南](../../references/background-music-guide.md)（需要 BGM 时）

本 Mode 的「词级时间轴」做法复用 Framed-Video 已验证的路径，见 [Framed-Video 的 cues_wordlevel.py](../framed-video/scripts/cues_wordlevel.py)：**whisper.cpp 拿词级时间戳 + 云端 ASR 拿文字 + difflib 对齐**，不要只用云端 ASR（mimo-v2.5-asr 与 asr-1.0 都**没有时间戳**）。

## 采集项

| 项 | 说明 |
| --- | --- |
| 素材 | 用户提供的视频文件路径（`.mp4` / `.mov` / `.mkv`）；**只有音频**时先转成带静态画面的容器再走本 Mode，否则请用户改走 Podcast-Repurpose |
| 目标平台 | 决定比例与时长上限：抖音/视频号 9:16（≤90s）、B 站 16:9（不限）、小红书 9:16（≤60s）、LinkedIn/公众号 1:1 |
| 目标时长 | 可以短于原素材；由「保留哪些段落」决定 |
| 是否要字幕 | 默认要（竖屏平台 85% 用户静音观看） |
| 字幕样式 | 默认抖音美好体 + 白字黑描边 + 底部 20% 位置 |
| 画面增强 | 保守调色（可选）、是否变速（0.5x–2x）、是否重构图（竖屏裁切） |
| 叠加图 | 要哪些图卡/数据卡（可选）；没有就只做字幕版 |
| BGM | 默认从 `bgm/` 曲库取；不需要则明确说「无 BGM」 |
| 讲者位置 | 裁切时的讲者位置（左/中/右），用于确定画面安全区 |

## 完整制作流程

产物目录：`<videoRoot>/<YYYYMMDD>/<作品名>/`（`videoRoot` 见 `config/paths.json`）。下面用 `W=<作品名>` 指代。

### 1. 素材体检

```bash
ffprobe -v error -show_entries format=duration,size,bit_rate \
  -show_entries stream=index,codec_type,codec_name,width,height,r_frame_rate,channels,sample_rate \
  -of json "素材.mp4"
```

记录：时长、分辨率、帧率、音轨声道与采样率、文件大小。**横屏素材要转 9:16 时，记下讲者位置**（左/中/右），后面裁切和叠加图安全区都要用。

### 2. 转写（文字 + 词级时间轴）

这一步产出后面所有环节的地基：**转写错了会一路错到字幕**。

```bash
# 2.1 云端 ASR 出文字（更准，尤其是专有名词）
# mimo-v2.5-asr：无时间戳，只出文字。结果不确定时用 MiniMax asr-1.0 交叉复核。
# 2.2 本地 whisper.cpp 出词级时间轴
/home/cfcloud/app/whisper/whisper.cpp/build/bin/whisper-cli \
  -m /home/cfcloud/app/whisper/models/ggml-large-v3-turbo-q8_0.bin \
  -f 16k单声道.wav -l zh -t 6 -ojf -of cue --vad -vm /home/cfcloud/app/whisper/models/ggml-silero-v5.1.2.bin
```

对齐与切行的现成实现直接用：

```bash
python3 modes/framed-video/scripts/cues_wordlevel.py --help
```

要点（来自该脚本的踩坑记录，务必遵守）：

- **silero VAD 在老录音上会漏**：跑完检查覆盖率，不足 30% 就**再跑一遍不带 VAD 的**。
- **whisper.cpp 开 `--vad` 时，token 级时间戳是「去掉静音后」的压缩时间**（实测偏 12–16 秒），段级时间戳才是原片时间。所以要**按段落把 token 时间按比例拉回该段的绝对区间**。
- **文字用云端 ASR，时间用 whisper**，再用 difflib 把 ASR 的字符序列对齐到 whisper 的字符序列，把时间赋给每个字。文字准、时间准。
- **中文按标点切行**：句末标点 > 逗号/顿号 > 硬断；硬断时若下一个字是句末标点就带上它（免得出现以「。」开头的行）。

转写完成后**抽查 2–3 段**确认文字与时间戳都对得上，再往下走。

### 3. 静音检测与跳切规划

```bash
ffmpeg -hide_banner -i "素材.mp4" -af "silencedetect=noise=-35dB:d=0.5" -f null - 2>&1 | grep silence
```

- 阈值 `-35dB`、最短静音 `0.5s` 是本 Mode 的固定参数。
- **静音总计 > 5s 时先告诉用户**，建议跳切后再继续 —— 长静音既浪费渲染时间，成片里也是死气。
- 两种跳切模式：
  - `remove`：硬跳切，适合抖音/视频号/小红书这类快节奏短视频。
  - `speed_up`：静音段 6 倍快放，适合 B 站/LinkedIn 这类长内容，不那么突兀。
- 切点**留 0.08s 余量**（`padding_seconds`），否则会把词尾切掉。

### 4. 读稿、定内容理解

**这一步不能跳。** 读完转写文本，回答：

- 讲者的**主主题**是什么？
- 哪些地方有**数字、统计、对比、清单、专业术语**？
- 哪里是**话题转折**（章节边界）？
- 情绪走向如何（兴奋 / 严肃 / 幽默）？

这些直接决定第 5 步叠加什么图。没有内容理解就做的图卡，一定是"用生成图掩盖编辑判断"。

### 5. 设计叠加图（可选，但要给人看过再做）

按内容理解提方案，**先把方案给用户确认再批量生成**。

| 叠加类型 | 用在哪 | 关键字段 |
| --- | --- | --- |
| `text_card` 术语卡 | 讲者引入专业术语 | `text` + `subtext` |
| `stat_card` 数字卡 | 讲者提到数字/百分比 | `stat`（数字）+ `text`（标签） |
| `callout` 要点框 | 讲者强调某个结论 | `text` + `callout_type`（info/warning/tip/quote） |
| `comparison` 对比卡 | 讲者比较 A 与 B | 左右标签与数值 |
| `bar_chart` / `pie_chart` / `line_chart` | 讲者引用数据或排名 | 数值数组 |
| `hero_title` 章节标题 | 话题转折处 | `text` + 可选 `subtitle` |
| `lower_third` 姓名条 | 开头自我介绍 | `text` |

规则（照抄源项目的做法）：

- **不要叠太满**：每分钟 3–6 个是甜区，再多就吵。
- **卡要卡在词上**：讲者说到相关词时才出现，不提前也不拖后。
- **每张卡 3–5 秒**：辅助说话人，不与说话人争。
- **类型要换着来**：不要连着五个 `text_card`。
- **卡在自然的停顿处**：讲者强调性停顿是好时机。

先出**一张样卡**给用户看，确认视觉方向后再做其余的。

### 6. 素材准备

```bash
# 6.1 字幕文件（由第 2 步的 cue 生成）
#     → $W/temp/subtitles/subs.ass
# 6.2 抽音轨并归一化（不要压原声）
ffmpeg -y -i "素材.mp4" -vn -ac 1 -ar 48000 -c:a pcm_s16le "$W/temp/audio/voice.wav"
ffmpeg -y -i "$W/temp/audio/voice.wav" -af "loudnorm=I=-14:LRA=11:TP=-1.5" -ar 48000 "$W/temp/audio/voice_norm.wav"
# 6.3 叠加图：用 PIL 画，字体用抖音美好体
#     → $W/temp/images/overlay_01.png
# 6.4 BGM：从 bgm/ 曲库取（默认纯音乐，避免与口播抢 2–4kHz 清晰度带）
```

叠加图用 `MiniMax-H3-Image` 生成的场合只有「需要插图/配图」，纯文字卡和数据卡用 PIL 画更准更快（字号、对齐、留白都可控）。生成图的调用见[执行 API 参考](../../tools/douzimi-api.md)。

### 7. 剪辑决策

产出「切点表 + 字幕样式 + 音频配置 + 叠加图时间轴」：

| 字段 | 说明 |
| --- | --- |
| `cuts[]` | 每段：`source` / `in_seconds` / `out_seconds` / `speed` / `reason` |
| `subtitles` | 是否开启、字体、字号、颜色、描边、位置、每行最大字数 |
| `audio` | 原声轨、`music`（音量、ducking）、`sfx` |
| `overlays[]` | 每张图卡的 `id` / `type` / `start_seconds` / `duration_seconds` / `content` / `position` |

跳切段的 `in/out` 必须落在**跳切后的素材时间轴**上，不是原素材 —— 两者差着被删掉的静音长度。

### 8. 合成

**顺序不能改**（每一步都依赖上一步的输出）：

```
跳切 → 画面增强 → 变速 → 重构图(裁切) → 烧字幕 → 叠加图 → 混音(BGM ducking) → 编码
```

- **画面增强**：本机没有 GFPGAN / MediaPipe，所以只做**保守的 ffmpeg 滤镜**，并且**如实告诉用户做了什么**：
  ```bash
  -vf "eq=brightness=0.02:saturation=1.05:contrast=1.03,unsharp=5:5:0.6:5:5:0.0"
  ```
  **不得声称做了人脸/眼部增强** —— 那需要 GFPGAN / Real-ESRGAN / MediaPipe，本机没有。
- **变速**：`setpts` / `atempo`（0.5x–2x），放在裁切**之前**。
- **重构图**：竖屏裁切按讲者位置固定裁一次（例如讲者居中 → 取中间 9:16），**不要假装做了人脸跟踪**；讲者在画面里移动很大时，提示用户这版需要手动微调。
- **烧字幕**：`subtitles` 滤镜烧 ASS，样式串强制指定字体与位置。
- **叠加图**：用 `overlay` 滤镜，按 `in_seconds`/`duration_seconds` 定时 `enable`。
- **BGM ducking**：
  ```bash
  -filter_complex "[1:a][0:a]sidechaincompress=threshold=0.02:ratio=9:attack=200:release=500[bgm];[0:a][bgm]amix=inputs=2:duration=first:normalize=0[a]"
  ```
  音乐在人声段降到人声下方约 **18–20 dB**。
- **编码**：`-c:v libx264 -crf 23 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000`。

目标体积（照抄源项目的平台表）：

| 平台 | 最长时长 | 目标体积 |
| --- | --- | --- |
| 小红书 / 视频号 | 90s | < 50 MB |
| 抖音 | 10 min | < 100 MB |
| YouTube Shorts | 60s | < 40 MB |
| YouTube / B 站 | 不限 | < 25 MB/分钟 |

超了就提高 `crf`（26–28）重编。**一条 66 秒的小红书视频 76MB 是不合格的**，应该压到 30MB 以内。

### 9. 质检

```bash
# 9.1 探测
ffprobe -v error -show_entries format=duration,size -show_entries stream=codec_type,width,height,pix_fmt -of json "成片.mp4"
# 9.2 抽帧看
ffmpeg -y -i "成片.mp4" -vf "select='eq(n\,30)+eq(n\,150)+eq(n\,300)'" -vsync vfr -frames:v 3 "$W/temp/qa_%02d.png"
```

逐帧确认：

- 字幕**在画面下方**，没有压住脸（竖屏时字幕必须落在下方 20%）。
- 画面没有过曝/偏色；暗部没糊。
- 切点没有把词切掉。
- 叠加图没有盖住讲者。
- 音频人声清楚，音乐只在人声下。

**有一步不过就重做那一步，不要在最终说明里掩盖。**

### 10. 交付

产出：成片 MP4 + 字幕文件 + 平台文案（标题 / 简介 / 标签 / 章节标记，来自转写的分段）+ 封面帧概念。

## 字幕规范（要点）

完整规则见[字幕规范](caption-guide.md)。要点：

- 中文**没有空格分词**，按标点/意群切，不要按空格切。
- 竖屏每条 **8–12 字**（全角），横屏 **12–16 字**。
- 阅读速度约 **6–8 字/秒**；最短显示 0.5s，最长 5s。
- 字幕**落在画面下方 20%**，绝不居中、绝不上半屏。
- 字体：**抖音美好体**（`font/DouyinSansBold-sans.ttf`）。
- 逐词高亮可用；不可用时退化为整条高亮，**不要静默降级**。

## 质量门槛与失败条件

以下任一成立即**不算完成**，必须返工：

- 转写抽查发现文字或时间戳对不上。
- 字幕压住人脸，或落在画面中部/上半屏。
- 切点把词尾切掉。
- 声称做了实际没做的增强（人脸/眼部/跟踪）。
- 成片超过平台体积上限。
- BGM 盖过人声。
- 叠加图盖住讲者。

## 目录结构

```
<videoRoot>/<YYYYMMDD>/<作品名>/
├── temp/
│   ├── audio/          # voice.wav / voice_norm.wav / bgm.mp3
│   ├── subtitles/      # subs.ass
│   ├── images/         # overlay_01.png …
│   ├── videos/         # 跳切后的中间片
│   └── docs/           # 转写稿、剪辑决策表
└── <作品名>-成片-vN.mp4
```

## 当前状态

**文档 + 脚本的最小可行版本，尚未完成真实作品验证。** 转写与字幕对齐全流程复用 Framed-Video 已验证的 whisper + 云端 ASR 路径；跳切、裁切、烧字幕、BGM ducking 与编码链路均用 ffmpeg 本地滤镜实现。本机**没有** GFPGAN / Real-ESRGAN / MediaPipe，因此**不做人脸与眼部增强、不做人脸跟踪裁切**，也不假装做了。用于真实作品并经用户确认前，不得对外宣称已验证。
