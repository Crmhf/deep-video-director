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

director 根据作品的叙事核心提供五种创作模式。每种模式有独立的内容结构、视觉方法和制作流程。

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

### Text-Image｜图文视频

把一段短文案做成「真实感风景视频 + 分层文字排版 + 背景音乐」的图文短片，没有旁白也没有字幕。布局库含 7 种从参考视频实测的排版（三段留白、错落标题、标题正文金句、上下对置、分段递进、短句对仗、长文居中），由决策脚本按你给的文案自动选布局、拆文字层级并校验行数与字号，再由渲染脚本合成。适合语录、观点、情绪短句、散文片段这类「文字自己就是主角」的内容。

> 状态：文档 + 脚本的最小可行版本，**尚未完成真实作品验证**。决策脚本已通过 9 类典型输入验证，渲染脚本已通过 7 个布局的端到端合成测试，但还没有用 AI 生成的真实背景产出过经用户确认的成片。

<!-- 待补充 workflow 图示 -->

### Stock-Footage-Video｜素材成片

把一段文案做成「现成视频素材 + 文字 + 音乐/配音」的短视频。背景来自素材库（Coverr / Pexels / Pixabay 的免费素材、用户自己的文件，或 AI 生成的片段），四种模板都按参考视频逐帧实测：纯视频加固定文字、文字一组组弹出、多场景切换读台词、长镜头叠化读台词。文案整理与素材获取的流程学习自开源项目 [MoneyPrinterTurbo](https://github.com/slmnb-lab/MoneyPrinterTurbo)，由取材、规划、配音、渲染四个脚本在本地合成。

> 状态：文档 + 脚本的最小可行版本，已用真实素材跑通四个模板的样片（文字位置与参考逐行比对、配音与字幕逐句核对），**样片尚待用户确认**。除 Coverr 外的素材站需要先申请免费的 API Key；Pexels 网页端有 Cloudflare 校验，需改用 API Key 或与浏览器同出口的代理。

<!-- 待补充 workflow 图示 -->

### Talking-Head｜真人口播成片

把一段**已经录好的真人口播素材**做成可直接发布的短视频：转写 → 静音跳切 → 画面增强 → 逐词字幕 → 可选叠加图 → 配乐 → 编码。转写走 whisper 词级时间轴 + 云端 ASR 文字的对齐路径；中文字幕按标点/意群切条、竖屏每条 8–12 字、落在画面下方 20%。适合课程讲解、访谈节选、产品口播这类「人已经出镜、画面只差包装」的内容。

> 状态：文档 + 脚本的最小可行版本，**尚未完成真实作品验证**。跳切、裁切、烧字幕、BGM ducking 与编码链路已用合成素材跑通端到端，字幕时间轴会按切点自动重映射。本机没有 GFPGAN / MediaPipe，**不做人脸眼部增强、不做人脸跟踪裁切**。

<!-- 待补充 workflow 图示 -->

### Podcast-Repurpose｜播客再利用

把一支**播客音频（或视频播客）**拆成一组可发布的短视频：波形卡剪辑、金句卡剪辑、纯字幕剪辑，外加一条可选的整集伴随版。核心原则是「播客原声就是产品」——不做不必要的重编码，不用生成图掩盖编辑判断，每条切片都要能脱离上下文独立成立并指回原单集。适合播客运营、访谈栏目、知识类音频的分发。

> 状态：文档 + 脚本的最小可行版本，**尚未完成真实作品验证**。三种版式已用合成素材跑通端到端。本机没有说话人分离模型，多说话人素材需人工标注归属。

<!-- 待补充 workflow 图示 -->

### Character-Animation｜角色动画

做一支**本地确定性渲染**的二维角色动画：绑定数据（部件 / 枢轴 / 层级 / 角度约束）+ 姿态库 + 动作时间轴，逐帧算出每个部件的变换再合成 MP4。角色是数据不是代码——换一个角色只换数据包，渲染器一行不改。表演四拍是 anticipation → action → hold → settle，停顿本身就是表演。适合卡通短片、吉祥物演示、角色化的知识讲解。

> 状态：文档 + 脚本的最小可行版本，**尚未完成真实作品验证**。绑定数据格式与质检口径移植自 OpenMontage 已验证的源仓库，渲染器改写为本机 pycairo 逐帧渲染（源项目用浏览器 + GSAP，本机无浏览器环境），**渲染观感与源项目不同**。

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
# 进入 skill 目录
cd ~/.cc-switch/skills/deep-video-director

# 复制配置模板
cp config/models.sample.js config/models.js

# 复制密钥模板，填写真实的 API Key（ak/ 目录不会被提交）
mkdir -p ak
cp config/key.sample.md ak/key.md
vim ak/key.md
```

需要配置的服务：

| 服务 | 用途 | 端点 |
|------|------|------|
| **douzimi 网关** | 文本创作 / 视觉理解 | `http://cf.douzimi.com:58728/v1` |
| **本地视频服务** | 分段视频（wan2.2-ti2v-5b） | `http://127.0.0.1:11446/v1`（本机 vLLM-Omni，不需要 Key） |
| **MiniMax 图片** | 关键帧文生图 + 图片编辑（MiniMax-H3-Image） | `https://api.minimax.cn/v1` |
| **MIMO** | 语音合成（TTS / 音色设计 / 音色克隆）+ 语音转文字（mimo-v2.5-asr） | `https://token-plan-cn.xiaomimimo.com` |
| **MiniMax 语音（降级）** | 同步语音合成 speech-2.8-hd/turbo；ASR 复核 asr-1.0 | `https://api.minimax.cn/v1` |

> ⚠️ **真实 API Key 只写在 `ak/key.md`**，`config/models.js` 在启动时从那里读取，自身不含凭据。`ak/` 与 `config/models.js` 都已被 `.gitignore` 排除，不会被提交到版本库。

> ⚠️ **分段视频走本机**，由 docker 容器 `vllmomni11446` 提供（跑的就是 `wan2.2-ti2v-5b` 本身）。该容器 `restart: "no"`，整机重启后不会自动拉起，用前确认：
> ```bash
> docker ps | grep vllmomni11446
> # 没有就启动：cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d
> ```

### 3. 配置产物目录

产物**不写进 skill 源码目录**，统一落在 `config/paths.json` 定义的外部目录（按日期分组）：

```bash
# 复制路径配置模板并按本机实际情况修改 videoRoot
cp config/paths.sample.json config/paths.json
vim config/paths.json
```

`config/paths.json` 同样是本机相关配置，已被 `.gitignore` 排除。

### 4. 验证配置

```bash
# 检查配置文件是否存在
ls -la config/models.js config/paths.json ak/key.md

# 检查本地视频服务是否在跑
curl -s http://127.0.0.1:11446/v1/models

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

- **模型**：`MiniMax-H3-Image`（接口返回图片 URL，生成后立即下载）
- **输出**：PNG 格式
- **存储**：`<作品名>/temp/images/分段01-关键帧.png`, `分段02-关键帧.png`, ...

### 步骤 4：生成分段视频

根据关键帧图片生成 2-5 秒的视频片段：

- **模型**：`wan2.2-ti2v-5b`（**本地视频服务**，`config.videoLocal`）
- **输出**：MP4 格式（实际分辨率对齐到 32 的倍数：`720x1280` → `704x1280`，固定 24fps）
- **存储**：`<作品名>/temp/videos/分段01.mp4`, `分段02.mp4`, ...

### 步骤 5：生成音频

生成旁白和背景音乐：

**旁白**：
- **模型**：`mimo-v2.5-tts`
- **音色**：从内置音色库选择
- **输出**：WAV 格式
- **存储**：`<作品名>/temp/audio/分段01-旁白.wav`, `分段02-旁白.wav`, ...

**背景音乐**：
- **来源**：由用户提供音频文件（本 skill 不配置音乐生成服务）
- **输出**：MP3 格式
- **存储**：`<作品名>/temp/audio/背景音乐.mp3`

### 步骤 6：合并输出

使用 FFmpeg 将所有素材合并为最终视频（**过程内容统一在 `<作品名>/temp/` 文件夹内并按素材类型分子目录**，Prompt、关键帧、分段视频、音频与合并中间产物放同一处；**最终成片写入 `<作品名>/`，每次构建递增版本号**）：

```bash
# 下面用 WORK=<作品名> TEMP=$WORK/temp 表示；实际路径由 config/paths.js / config/paths.py 给出

# 合并分段视频
ls "$TEMP"/videos/分段*.mp4 | sort > "$TEMP/video-list.txt"
ffmpeg -f concat -safe 0 -i "$TEMP/video-list.txt" -c copy "$TEMP/合并视频.mp4"

# 合并旁白音频
AUDIO_FILES=$(ls "$TEMP"/audio/分段*-旁白.wav | sort)
ffmpeg -i "concat:$AUDIO_FILES" -c copy "$TEMP/合并旁白.wav"

# 混合背景音乐和旁白（背景音乐音量 20%）
ffmpeg -i "$TEMP/合并旁白.wav" -i "$TEMP/audio/背景音乐.mp3" \
  -filter_complex "[0:a]volume=1.0[v];[1:a]aloop=loop=-1:size=2e+09,atrim=0:<总时长>,volume=0.2[m];[v][m]amix=inputs=2:duration=longest[out]" \
  -map "[out]" "$TEMP/混合音频.wav"

# 合并音视频
ffmpeg -i "$TEMP/合并视频.mp4" -i "$TEMP/混合音频.wav" \
  -c:v copy -c:a aac -b:a 192k -ar 44100 -ac 2 -shortest "$TEMP/合并音视频.mp4"

# 烧录字幕，成片输出到 <作品名>/，构建版本号递增，不覆盖旧版本
BUILD_N=$(( $(ls "$WORK"/<作品名>-成片-*.mp4 2>/dev/null | wc -l) + 1 ))
ffmpeg -i "$TEMP/合并音视频.mp4" -vf "subtitles='$TEMP/subtitles/字幕.srt':charenc=UTF-8" \
  -c:v libx264 -preset fast -crf 20 -c:a copy -r 30 \
  "$WORK/<作品名>-成片-v${BUILD_N}.mp4"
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
- [Text-Image](./modes/text-image/) - 图文视频模式（尚未完成真实作品验证）
- [Framed-Video](./modes/framed-video/) - 装框视频模式（尚未完成真实作品验证）
- [Stock-Footage-Video](./modes/stock-footage-video/) - 素材成片模式（四个模板已出样片，待用户确认）
- [Talking-Head](./modes/talking-head/) - 真人口播成片模式（尚未完成真实作品验证）
- [Podcast-Repurpose](./modes/podcast-repurpose/) - 播客再利用模式（尚未完成真实作品验证）
- [Character-Animation](./modes/character-animation/) - 角色动画模式（尚未完成真实作品验证）
- [全部 Mode 索引](./modes/README.md) - 按视频类型快速选型

## 项目结构

```
deep-video-director/
├── ak/                    # 真实 API Key（本地私有，不提交）
│   └── key.md             #   所有服务的密钥，models.js 从这里读
├── config/
│   ├── models.js          # 模型配置（不提交）
│   ├── models.sample.js   # 配置模板（提交到版本库）
│   ├── key.sample.md      # 密钥模板（提交到版本库，复制成 ak/key.md）
│   ├── paths.js           # 产物路径解析（Node）
│   ├── paths.py           # 产物路径解析（Python）
│   ├── paths.json         # 产物根目录（本机绝对路径，不提交）
│   └── paths.sample.json  # 路径配置模板（提交到版本库）
├── modes/
│   ├── animated-explainer/ # 动画解说模式
│   ├── cinematic-drama/    # 剧情影像模式
│   ├── classical-poem/     # 古诗词丝帛视频模式
│   ├── storytime-animation/# 故事动画模式
│   ├── text-image/          # 图文视频模式（布局库 + 决策/渲染/资产脚本）
│   └── stock-footage-video/ # 素材成片模式（取材/规划/配音/渲染脚本 + 四个实测模板）
├── mp4/down/               # 素材库（按场景分目录，不提交）
├── font/                   # 共享字体（各 Mode 通用）
├── references/
│   ├── video-creation-workflow.md  # 完整流程指南
│   ├── keyframe-generation-guide.md
│   ├── segment-video-generation-guide.md
│   ├── background-music-guide.md
│   ├── voiceover-guide.md
│   ├── video-merging-guide.md
│   └── ...
├── voices/                # 内置音色库（软链接 → /home/cfcloud/app/asset/voices/）
├── bgm/                   # 共享背景音乐库（各 Mode 通用）
├── SKILL.md               # Agent Skill 定义
└── README.md              # 本文件
```

> 产物**不落在本目录**。所有过程文件与成片写到 `config/paths.json` 里的 `videoRoot`，按 `<videoRoot>/<YYYYMMDD>/<作品名>/` 组织，过程文件再按素材类型分 `temp/images|videos|audio|subtitles|docs`。

## 常见问题

### Q1: 如何获取 API Key？

- **douzimi 网关**（文本/视觉）：联系服务管理员获取（端点 `http://cf.douzimi.com:58728/v1`）
- **本地视频服务**（分段视频）：**不需要 Key**。跑在本机 docker 容器 `vllmomni11446`（`http://127.0.0.1:11446/v1`），用前确认容器在跑：`cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d`
- **MiniMax 图片**：访问 https://www.minimaxi.com/ 注册并获取（端点 `https://api.minimax.cn/v1`）
- **MIMO**：访问 https://mimo.mi.com/ 注册并获取；`tp-` 开头的 Token Plan 密钥必须配对应区域端点（国内为 `token-plan-cn`）
- **素材站**（仅 Stock-Footage-Video 从素材站取材时需要）：Coverr 不需要 Key；Pexels / Pixabay / Unsplash 的免费 API Key 同样写在 `ak/key.md`（`- pexels.apiKey: <Key>` 等，见[素材获取指南](./modes/stock-footage-video/material-guide.md)）

### Q2: models.js 和 models.sample.js 有什么区别？API Key 放哪？

- `models.sample.js` 是配置模板，提交到版本库；`models.js` 是本地配置，被 `.gitignore` 排除
- **两者都不含真实 Key**：API Key 统一写在 `ak/key.md`（`ak/` 目录被 `.gitignore` 排除，不提交），`models.js` 启动时从那里读
- 换 Key 只改 `ak/key.md`，不用动 `models.js`
- 同理：`paths.sample.json` / `paths.json` 是产物路径的模板与真实配置（后者含本机绝对路径，也被 `.gitignore` 排除）

### Q3: 需要安装什么依赖？

- **FFmpeg**：用于视频合并与图文视频合成
  - macOS: `brew install ffmpeg`
  - Ubuntu: `sudo apt install ffmpeg`
  - Windows: `winget install Gyan.FFmpeg`
- **Python 3 + Pillow**：Text-Image 与 Stock-Footage-Video 模式需要（决策脚本与渲染脚本）；Stock-Footage-Video 另需 numpy（配音整理与文字层合成）
  - `pip install Pillow numpy`
- **中文字体**：Text-Image 默认使用系统自带的 Songti SC Bold（衬线）与 Heiti SC Medium（黑体）；也可以把字体放进 `modes/text-image/assets/font/` 后运行 `scan_assets.py` 登记。Stock-Footage-Video 的粗黑体用共享素材库的 `font/DouyinSansBold-sans.ttf`（`font/` 是指向 `/home/cfcloud/app/asset/font/` 的软链接），宋体与常规字重取系统 Noto Sans / Serif CJK（Ubuntu：`apt install fonts-noto-cjk`），或把字体放进技能根目录的 `font/`。

### Q4: 视频比例怎么选择？

| 平台 | 推荐比例 | 关键帧 size |
|------|---------|-----------|
| 抖音、快手、TikTok | 9:16 竖屏 | 720x1280 |
| YouTube、B站 | 16:9 横屏 | 1280x720 |
| 小红书 | 3:4 竖版 | 768x1024 |
| Instagram | 1:1 方形 | 1024x1024 |

size 必须落在 MiniMax 图片接口的面积区间 655,360 ~ 20,000,000 像素内，旧的 `576x1024` 会被拒绝。权威映射见 [关键帧生成指南](./references/keyframe-generation-guide.md)。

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
