# Modes（视频类型目录）

本目录按**视频类型**分门别类。每个 Mode 决定内容目标、叙事方式、素材结构、声音角色、写作重点和制作流程；选定 Mode 后再去它的 `styles/` 选视觉语言，最后确认视频规格。

完整流程见主 skill 的 [SKILL.md](../SKILL.md)。本文件只是**目录索引**：帮你快速判断该进哪个 Mode。

## 怎么选

| 你要做的东西 | 进哪个 Mode |
| --- | --- |
| 我录了一段自己出镜说话，把它做成短视频 | **[Talking-Head](#talking-head-真人口播成片)** |
| 一期播客/访谈音频，剪成几条短视频和金句卡 | **[Podcast-Repurpose](#podcast-repurpose-播客再利用)** |
| 卡通/吉祥物角色做表演动作 | **[Character-Animation](#character-animation-角色动画)** |
| 我讲一个故事，动画重现我或身边的人 | [Storytime Animation](storytime-animation/workflow.md) |
| 讲清楚一个概念/历史/知识，配旁白和动画 | [Animated Explainer](animated-explainer/workflow.md) |
| 一段文案做成「风景实拍 + 分层文字 + 配乐」 | [Text-Image](text-image/workflow.md) |
| 横屏/1:1 主体加上下标题包装，不重剪 | [Framed-Video](framed-video/workflow.md) |
| 一段文案配现成素材库视频 + 文字 | [Stock-Footage-Video](stock-footage-video/workflow.md) |
| 人物行动、对白、戏剧冲突的短剧/微电影 | [Cinematic Drama](cinematic-drama/workflow.md) |
| 古诗词按景拆分，中国画静帧 + 竖排毛笔字幕 | [Classical Poem](classical-poem/workflow.md) |

**尚未建立专属 Mode 的类型不得冒充已支持流程** —— 明确说明缺什么，与用户一起定义，别静默套用别的 Mode。

## 本次新增的三个 Mode

这三个 Mode 移植自开源项目 [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) 的同名 pipeline，按本 skill 的模型栈（`config/models.js`）、字体（`font/DouyinSansBold-sans.ttf` 抖音美好体）和本地工具链改写。

### Talking-Head（真人口播成片）

把**已经录好的真人口播素材**做成可直接发布的短视频：转写 → 静音跳切 → 画面增强 → 逐词字幕 → 可选叠加图 → 配乐 → 编码。

- **主文档**：[workflow.md](talking-head/workflow.md) ｜ **字幕规范**：[caption-guide.md](talking-head/caption-guide.md)
- **脚本**：`plan_talking_head.py`（静音检测 → 跳切计划）、`render_talking_head.py`（切 → 裁 → 烧字幕 → 混音 → 编码，**字幕时间轴按切点自动重映射**）
- **不需要 AI 视频模型**：画面来自用户素材，动作靠剪辑。
- **本机没有** GFPGAN / MediaPipe，所以**不做人脸眼部增强、不做人脸跟踪裁切**，如实告知用户。

### Podcast-Repurpose（播客再利用）

把一支**播客音频（或视频播客）**拆成一组可发布的短视频：波形卡剪辑、金句卡剪辑、纯字幕剪辑，外加一条可选的整集伴随版。

- **主文档**：[workflow.md](podcast-repurpose/workflow.md) ｜ **版式规范**：[layout-guide.md](podcast-repurpose/layout-guide.md)
- **脚本**：`plan_repurpose.py`（高光候选打分）、`render_repurpose.py`（audiogram / quote_card / caption 三种版式出片）
- **核心原则**：播客原声就是产品 —— 不做不必要的重编码，不用生成图掩盖编辑判断。
- **本机没有**说话人分离模型，多说话人素材需人工标注归属。

### Character-Animation（角色动画）

做一支**本地确定性渲染**的二维角色动画：绑定数据（部件 / 枢轴 / 层级 / 角度约束）+ 姿态库 + 动作时间轴，逐帧算出每个部件的变换再合成 MP4。

- **主文档**：[workflow.md](character-animation/workflow.md) ｜ **绑定规范**：[rig-guide.md](character-animation/rig-guide.md)
- **脚本**：`build_rig.py` → `build_pose_library.py` → `build_action_timeline.py` → `render_rig.py`（pycairo 逐帧渲染 + 帧差检查）
- **不需要 AI 视频模型**：角色动作来自绑定数据插值，不是 AI 生成的运动。
- **角色是数据不是代码** —— 换角色只换数据包，渲染器一行不改。

## 其余七个 Mode

| Mode | 一句话 | 状态 |
| --- | --- | --- |
| [Storytime Animation](storytime-animation/workflow.md) | 第一人称讲述者 + 个人经历驱动，用动画重现自己或身边人的故事 | 已完成首支五片段作品的生成与质量验证 |
| [Animated Explainer](animated-explainer/workflow.md) | 用旁白和动画把一个概念/理论/历史讲清楚 | 已完成多期实作验证 |
| [Cinematic Drama](cinematic-drama/workflow.md) | 人物行动、对白、戏剧冲突驱动的 AI 电影/短剧/微电影 | 已完成端到端作品验证 |
| [Classical Poem](classical-poem/workflow.md) | 古诗词按景拆分，无字中国画静帧 + 锁定镜头局部动画 + 竖排毛笔字幕 | 源仓库验证，待本 skill 内真实作品验证 |
| [Text-Image](text-image/workflow.md) | 真实感风景视频 + 分层文字排版 + BGM 的图文短片 | 文档 + 脚本的最小可行版本，未完成真实作品验证 |
| [Framed-Video](framed-video/workflow.md) | 横屏/1:1 主体装进 9:16 容器，上标题下品牌，只包装不重剪 | 文档 + 脚本的最小可行版本，未完成真实作品验证 |
| [Stock-Footage-Video](stock-footage-video/workflow.md) | 现成素材库视频 + 文字 + BGM/配音的短视频 | 文档 + 脚本的最小可行版本，未完成真实作品验证 |

**验证状态不能含糊**：未经用户确认成片前，不得对外宣称已验证。

## 共用的东西

以下能力跨 Mode 复用，**不要**在各 Mode 里重复造：

| 内容 | 位置 |
| --- | --- |
| 模型与路由（文本 / 图片 / 视频 / TTS / ASR） | [`config/models.js`](../config/models.js) |
| 产物目录约定 | [`config/paths.json`](../config/paths.json) |
| 中文字体 | [`font/DouyinSansBold-sans.ttf`](../font/)（抖音美好体，OFL 1.1 可商用） |
| 内置音色库 | [`voices/`](../voices/) |
| 背景音乐曲库 | [`bgm/`](../bgm/) |
| 共享制作流程 | [`references/video-creation-workflow.md`](../references/video-creation-workflow.md) |
| 旁白 / 字幕 / 关键帧 / 分段视频指南 | [`references/`](../references/) |
| 执行 API 参考 | [`tools/douzimi-api.md`](../tools/douzimi-api.md) |

## 加新 Mode 的规矩

1. 新 Mode 放 `modes/<mode>/`，**类型专属的流程、style 和 Prompt 方法留在该 Mode 内**；
2. 只有**真正跨类型复用**的能力才提升到 `references/`；
3. 不设 style 的 Mode（比如 Stock-Footage-Video）由模板承担「选哪一类成片」的角色；
4. 新 Mode 建好后，**未经真实作品验证不得标记为已验证**。
