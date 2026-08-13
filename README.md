<h1 align="center">director</h1>

<p align="center">
  <strong>从创意、剧本和视觉开发，到可以进入剪辑的完整视频素材。</strong>
</p>

<p align="center">
  <img src="./repository-assets/repository-covers/director-cover.png" alt="director：从创意到完整视频的导演 Agent Skill" width="100%">
</p>

<p align="center">
  <a href="./SKILL.md"><img alt="Agent Skill" src="https://img.shields.io/badge/Agent-Skill-111111"></a>
  <a href="./LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2EA44F"></a>
</p>

<p align="center">
  <a href="#关于-director">关于</a> ·
  <a href="#创作模式">创作模式</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#视频构建流程">构建流程</a> ·
  <a href="#使用示例">使用示例</a>
</p>

## 关于 director

`director` 是一个用于导演和制作完整视频的 Agent Skill。

你可以从一句主题、一段亲身经历，或一份定稿剧本开始。director 会帮助你梳理内容、完成讲稿或制作拆解、确定视觉方向、设计人物与声音、规划镜头，并继续生成可供剪辑的视频片段。

它适合希望与 Agent 一起完成整支视频的人，而不只是获得一段文案、一组分镜或一个孤立镜头。

## 创作模式

director 根据作品的叙事核心提供四种创作模式。每种模式有独立的内容结构、视觉方法和制作流程。

### Animated Explainer｜动画解说

把抽象概念、人物思想和知识主题转化为具体场景、人物行动与视觉隐喻。适合解释概念、机制、理论、历史事件和知识主题。

<img src="./repository-assets/workflow-diagrams/animated-explainer-workflow.png" alt="Animated Explainer 制作流程" width="100%">

### Storytime Animation｜故事动画

让讲述者既能面对观众回看往事，也能进入事件重现，在讲述与表演之间自然切换。适合亲身经历、身边人的故事，以及明确说明经过改编或虚构的第一人称作品。

<img src="./repository-assets/workflow-diagrams/storytime-animation-workflow.png" alt="Storytime Animation 制作流程" width="100%">

### Cinematic Drama｜剧情影像

用统一的人物、场景和声音建立连续的剧情世界，让表演、对白、动作与镜头共同推动故事。适合把已有世界观、人物设定和剧本制作成 AI 电影、AI 漫剧、短剧或微电影。

<img src="./repository-assets/workflow-diagrams/cinematic-drama-workflow.png" alt="Cinematic Drama 制作流程" width="100%">

### Classical Poem｜古诗词丝帛视频

将中国古诗词按景拆分，生成无字中国画静帧，通过锁定镜头、锚点可控的局部动画呈现诗意，叠加竖排毛笔字幕与古风背景音乐。适合把唐诗、宋词、古文等古典文本转化为具有水墨、工笔、青绿或宣纸书法美学的动态视频。

<!-- 待补充 workflow 图示 -->

## 快速开始

### 1. 安装 Skill

将本仓库克隆或复制到你的 Agent 可以读取的 skills 目录：

```bash
# 克隆仓库
git clone <repository-url> ~/.cc-switch/skills/deep-video-director

# 或者直接复制
cp -r /path/to/director ~/.cc-switch/skills/deep-video-director
```

### 2. 配置 API Key

director 使用多个 AI 服务来生成视频素材。首次使用前需要配置 API Key：

```bash
# 进入配置目录
cd ~/.cc-switch/skills/deep-video-director/config

# 复制配置模板
cp models.sample.js models.js

# 编辑配置文件，填写真实的 API Key
vim models.js
```

需要配置的服务：

| 服务 | 用途 | 获取地址 |
|------|------|---------|
| **MIMO** | 语音合成（TTS） | https://mimo.mi.com/ |
| **MiniMax** | 音乐生成 | https://www.minimaxi.com/ |
| **douzimi（图片）** | 关键帧生成 | `http://192.168.110.88:11445` |
| **douzimi（视频）** | 分段视频生成 | `http://192.168.110.88:11446` |

> ⚠️ `models.js` 包含真实的 API Key，已被 `.gitignore` 排除，不会被提交到版本库。

### 3. 准备工作目录

```bash
# 创建临时目录（用于存放中间文件）
mkdir -p temp

# 创建输出目录（用于存放最终视频）
mkdir -p output
```

### 4. 验证配置

```bash
# 检查配置文件是否存在
ls -la config/models.js

# 检查 FFmpeg 是否安装（用于视频合并）
ffmpeg -version
```

## 视频构建流程

director 使用六步流程创建完整视频：

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ 1. 需求收集  │ →  │ 2. 分镜脚本  │ →  │ 3. 关键帧   │
└─────────────┘    └─────────────┘    └─────────────┘
                                              ↓
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ 6. 最终输出  │ ←  │ 5. 音频生成  │ ←  │ 4. 视频生成  │
└─────────────┘    └─────────────┘    └─────────────┘
```

### 步骤 1：需求收集

确定视频的基本参数：

- **主题**：视频要讲述什么内容
- **风格**：动画解说 / 故事动画 / 剧情影像
- **比例**：9:16 竖屏 / 16:9 横屏 / 4:3 / 3:4 / 1:1
- **时长**：短视频 (15-30秒) / 中视频 (1-3分钟) / 长视频 (3-5分钟)
- **旁白**：是否需要，选择音色
- **背景音乐**：是否需要，选择风格

### 步骤 2：分镜脚本

将视频拆分为多个 2-5 秒的分段，每个分段包含：

```markdown
## 第 N 段（起始秒-结束秒）

**配图关键词**: [风格]，[主体]，[场景]，[动作]（比例不写入，由 API size 参数控制）

**画面**: 详细的画面描述

**旁白**: 完整的旁白文本

**字幕**: 从旁白提取的关键字幕
```

### 步骤 3：生成关键帧

根据分镜脚本的"配图关键词"生成关键帧图片：

- **模型**：`qwen-image-flash`
- **输出**：PNG 格式
- **存储**：`temp/<作品名>/分段01-关键帧.png`, `分段02-关键帧.png`, ...

### 步骤 4：生成分段视频

根据关键帧图片生成 2-5 秒的视频片段：

- **模型**：`wan2.2-ti2v-5b`
- **输出**：MP4 格式
- **存储**：`temp/<作品名>/分段01.mp4`, `分段02.mp4`, ...

### 步骤 5：生成音频

生成旁白和背景音乐：

**旁白**：
- **模型**：`mimo-v2.5-tts`
- **音色**：从内置音色库选择
- **输出**：WAV 格式
- **存储**：`temp/<作品名>/分段01-旁白.wav`, `分段02-旁白.wav`, ...

**背景音乐**：
- **模型**：`music-2.6`
- **输出**：MP3 格式
- **存储**：`temp/<作品名>/背景音乐.mp3`

### 步骤 6：合并输出

使用 FFmpeg 将所有素材合并为最终视频（**过程内容统一在 `temp/<作品名>/` 文件夹内**，Prompt、关键帧、分段视频、音频与合并中间产物放同一处；**最终成片写入 `output/<作品名>/`，每次构建递增版本号**）：

```bash
# 合并分段视频
ffmpeg -f concat -safe 0 -i filelist.txt -c copy temp/<作品名>/merged_video.mp4

# 合并旁白音频
ffmpeg -i "concat:分段01-旁白.wav|分段02-旁白.wav|..." -c copy temp/<作品名>/merged_voiceover.wav

# 混合背景音乐和旁白（背景音乐音量 20%）
ffmpeg -i merged_voiceover.wav -i 背景音乐.mp3 \
  -filter_complex "[0:a]volume=1.0[v];[1:a]volume=0.2[m];[v][m]amix=inputs=2:duration=longest[out]" \
  -map "[out]" temp/<作品名>/mixed_audio.wav

# 添加字幕
ffmpeg -i merged_video.mp4 -vf "subtitles=字幕.srt" -c:a copy temp/<作品名>/video_with_subs.mp4

# 最终合并：输出到 output/<作品名>/，构建版本号递增，不覆盖旧版本
mkdir -p "output/<作品名>"
BUILD_N=$(( $(ls output/<作品名>/<作品名>-成片-*.mp4 2>/dev/null | wc -l) + 1 ))
ffmpeg -i video_with_subs.mp4 -i mixed_audio.wav \
  -c:v copy -c:a aac -b:a 192k \
  -map 0:v:0 -map 1:a:0 \
  "output/<作品名>/<作品名>-成片-v${BUILD_N}.mp4"
```

## 使用示例

### 示例 1：制作动画解说

```
使用 director 创作一支两分钟动画科普视频，主题是"为什么人会拖延"。

需求：
- 风格：动画解说
- 比例：16:9 横屏（YouTube）
- 时长：2 分钟
- 旁白：温厚沉稳青年男声
- 背景音乐：温馨治愈

请先和我确认讲稿与分镜脚本。
```

### 示例 2：制作个人故事

```
使用 director 把这段亲身经历制作成 Storytime Animation。

故事：[在这里描述你的故事]

需求：
- 风格：故事动画
- 比例：9:16 竖屏（抖音）
- 时长：30 秒
- 旁白：磁性沧桑中年男声
- 背景音乐：悲伤抒情

请先和我一起整理故事细节。
```

### 示例 3：制作剧情影像

```
使用 director 的 Cinematic Drama Mode，把这场对决制作成 AI 漫剧。

剧本：[在这里粘贴你的剧本]

需求：
- 风格：剧情影像
- 比例：16:9 横屏
- 时长：3 分钟
- 旁白：多角色配音
- 背景音乐：紧张悬疑

请先建立人物、角色声音和场景参考。
```

### 示例 4：制作古诗词视频

```
使用 director 的 Classical Poem Mode，把白居易的《钱塘湖春行》制作成古诗词丝帛视频。

需求：
- 风格：古诗词丝帛视频
- 画风流派：水墨卷轴
- 比例：9:16 竖屏
- 时长：约 1 分钟
- 旁白：温润沉稳青年男声朗诵原诗
- 背景音乐：古风国乐，笛子主旋律

请先和我确认诗句分组、分镜脚本与画面风格。
```

## 内置音色库

director 提供 17 种内置音色，覆盖男声、女声、童声和英文音色。**唯一权威清单在 [reference-asset-library.md](./references/reference-asset-library.md)**（含稳定标识、声音描述、时长、文件路径与 SHA-256），本处不再重复维护音色表。新增或修改音色只更新该文件，避免多份清单不同步。

## 参考文档

### 流程指南

- [视频创建完整流程](./references/video-creation-workflow.md) - 六步流程详细说明
- [关键帧生成指南](./references/keyframe-generation-guide.md) - 图片生成最佳实践
- [分段视频生成指南](./references/segment-video-generation-guide.md) - 视频生成技巧
- [背景音乐生成指南](./references/background-music-guide.md) - 音乐生成说明
- [旁白生成指南](./references/voiceover-guide.md) - TTS 使用指南
- [视频合并指南](./references/video-merging-guide.md) - FFmpeg 合并教程

### Prompt 指南

- [视频 Prompt 指南](./references/video-prompt-guide.md) - 通用 Prompt 编写规则
- [视频生成提示指南](./references/video-generation-prompt-guide.md) - 跨模式通用规则
- [人物参考图指南](./references/character-reference-image-guide.md) - 人物规划与参考图
- [音色参考指南](./references/voice-reference-guide.md) - 音频转换与管理

### 创作模式

- [Animated Explainer](./modes/animated-explainer/) - 动画解说模式
- [Storytime Animation](./modes/storytime-animation/) - 故事动画模式
- [Cinematic Drama](./modes/cinematic-drama/) - 剧情影像模式
- [Classical Poem](./modes/classical-poem/) - 古诗词丝帛视频模式

## 项目结构

```
deep-video-director/
├── config/
│   ├── models.js          # 模型配置（真实 API Key，不提交）
│   └── models.sample.js   # 配置模板（提交到版本库）
├── modes/
│   ├── animated-explainer/ # 动画解说模式
│   ├── cinematic-drama/    # 剧情影像模式
│   ├── classical-poem/     # 古诗词丝帛视频模式
│   └── storytime-animation/# 故事动画模式
├── references/
│   ├── video-creation-workflow.md  # 完整流程指南
│   ├── keyframe-generation-guide.md
│   ├── segment-video-generation-guide.md
│   ├── background-music-guide.md
│   ├── voiceover-guide.md
│   ├── video-merging-guide.md
│   └── ...
├── temp/                  # 过程内容（每支作品一个 temp/<作品名>/ 子文件夹，不提交）
├── output/                # 最终成片（每支作品一个 output/<作品名>/ 子文件夹，不提交）
├── voices/                # 内置音色库
├── SKILL.md               # Agent Skill 定义
└── README.md              # 本文件
```

## 常见问题

### Q1: 如何获取 API Key？

- **MIMO**：访问 https://mimo.mi.com/ 注册并获取
- **MiniMax**：访问 https://www.minimaxi.com/ 注册并获取
- **douzimi**：内网服务（图片 `http://192.168.110.88:11445`、视频 `http://192.168.110.88:11446`），联系服务管理员获取

### Q2: models.js 和 models.sample.js 有什么区别？

- `models.sample.js` 是配置模板，提交到版本库，不包含真实 Key
- `models.js` 是真实配置，包含 API Key，被 `.gitignore` 排除

### Q3: 需要安装什么依赖？

- **FFmpeg**：用于视频合并
  - macOS: `brew install ffmpeg`
  - Ubuntu: `sudo apt install ffmpeg`
  - Windows: `winget install Gyan.FFmpeg`

### Q4: 视频比例怎么选择？

| 平台 | 推荐比例 |
|------|---------|
| 抖音、快手、TikTok | 9:16 竖屏 |
| YouTube、B站 | 16:9 横屏 |
| 小红书 | 3:4 竖版 |
| Instagram | 1:1 方形 |

### Q5: 旁白音色怎么选择？

- **纪录片/解说**：温厚沉稳青年男声、冷静知性成年女声
- **情感故事**：磁性沧桑中年男声、温柔治愈成年女声
- **活泼内容**：灵动活泼年轻女声、明亮高亢青年音
- **儿童内容**：童真自然女童声、清澈自然少年音

## 许可证

本仓库的原创内容采用 [MIT License](./LICENSE) 开源。第三方文档和外部链接内容仍遵循各自权利人的许可条款。

<p align="center">
  <strong>如果你想和 Agent 一起导演出更好的视频，欢迎试用、分享，并为这个项目点一个 Star。</strong>
</p>
