# Classical Poem（古诗词丝帛视频）

## 核心目标

把中国古诗词（或古文）转化为一支具有中国画美学、竖屏或用户指定比例的动态视频。视频不是“给一张古画做推镜”，而是：

- 按诗句语义把诗拆成若干景；
- 每景生成一张无文字的中国画静帧；
- 以关键帧为起始画面生成图生视频，让画中该动的部分自然动起来（水纹、鸟翼、柳枝、马蹄等），同时锁定镜头；
- 用毛笔字体逐字题写诗句作为字幕；
- 场景之间使用共享合并流程拼接；
- 叠加连续古风背景音乐，最终输出成片。

本 Mode 的视频生产路径与 `deep-video-director` 共享的关键帧驱动流程一致：使用 `MiniMax-H3-Image` 生成关键帧、`wan2.2-ti2v-5b` 生成分段视频、mimo TTS 生成朗诵/旁白、FFmpeg 合并输出（背景音乐由用户提供）。

## 适用边界

在以下情况选择本 Mode：

- 视频的核心是一首完整的中国古诗词、古文或类似古典文本。
- 内容主要依靠诗句朗诵/解说与中国画视觉呈现成立。
- 希望画面呈现水墨、工笔、青绿、宣纸等中国传统绘画美学。

如果内容以个人经历与第一人称讲述为主，使用 [Storytime Animation](../storytime-animation/workflow.md)。
如果内容以解释现代概念、机制、理论为主，使用 [Animated Explainer](../animated-explainer/workflow.md)。
如果内容以人物行动、对白与戏剧冲突为主，使用 [Cinematic Drama](../cinematic-drama/workflow.md)。

## 必须读取

开始诗词分组与文案写作前完整读取：

- [朗诵/解说文案写作指南](recitation-script-guide.md)

开始视频 Prompt 时完整读取：

- [视频创建完整流程](../../references/video-creation-workflow.md)
- [关键帧生成指南](../../references/keyframe-generation-guide.md)
- [分段视频生成指南](../../references/segment-video-generation-guide.md)
- [共享视频生成 Prompt 指南](../../references/video-generation-prompt-guide.md)
- [导演与连续性实践笔记](../../references/community-directing-notes.md)
- [专属视频 Prompt 指南](video-prompt-guide.md)

需要发布封面时完整读取：

- [封面图生成指南](video-cover-image-guide.md)

## 完整制作流程

1. **读诗、分组并保存文案。** 识别标题、作者、时代、地点、季节、时间、意象、动作、情绪弧线。按 [朗诵/解说文案写作指南](recitation-script-guide.md) 完成诗句分组、朗诵节奏与现代解说（如有）。向用户展示完整文案和拆分结果，确认后保存为作品文档目录中的 `旁白.md`。
2. **建立 Scene Ledger。** 为每一景建立 ledger：本景诗句、明确可见名词、一个主动作、前景/中景/远景/天空、在整首诗中的情绪作用、禁止出现的其他场景物象。
3. **选择 style 并定义系列 Bible。** 从本 Mode 的 style 列表中选择一种中国画通道（水墨卷轴、工笔花鸟、青绿山水、宣纸书法），并统一该支作品的“中国画 DNA”：笔触、时代合理性、低饱和颜料、细节密度、留白比例、印章位置。
4. **整理分镜脚本。** 按 [视频创建完整流程](../../references/video-creation-workflow.md) 为每个片段写清配图关键词、画面、字幕与音色；比例沿用创建视频时确定的值，不再重复选择。
5. **逐片段生成关键帧。** 按 [关键帧生成指南](../../references/keyframe-generation-guide.md) 使用 `MiniMax-H3-Image` 生成关键帧：比例通过 API `size` 参数继承，prompt 不写比例词；画面右侧留出两列竖排题字安全区；不生成文字、水印、现代物体。
6. **逐片段生成分段视频。** 按 [分段视频生成指南](../../references/segment-video-generation-guide.md) 使用 `wan2.2-ti2v-5b`，以关键帧为起始画面做图生视频。遵循本 Mode 的锁定镜头与静态锚点原则，写清运镜、主体动作、场景变化与氛围，与关键帧保持视觉连贯。
7. **选择音色路线并生成音频。** 按主 `SKILL.md` 的共享流程执行：先只生成片段 1 交给用户确认，确认后锁定统一音色锚点，再并行生成后续片段。背景音乐由用户提供（古风国乐方向），本 skill 不配置音乐生成服务。
8. **合并输出并交付。** 按 [视频合并指南](../../references/video-merging-guide.md) 用 FFmpeg 合并分段视频、朗诵/旁白与背景音乐，添加字幕。本 Mode 默认使用竖排毛笔字幕风格，可在合并时通过字幕样式参数指定字体 `MaShanZheng` 与从右至左排列。
9. **按需制作封面。** 需要发布封面时，读取本 Mode 的 [封面指南](video-cover-image-guide.md)。

## 关于后期脚本

本 Mode 当前为文档驱动最小可行版本，不内置独立 Python/Shell 脚本。竖排毛笔字幕、场景交叉溶解、最终 QA 等能力当前复用 `deep-video-director` 共享的合并与字幕流程。后续如需针对古诗词视频定制字幕生成、场景转场或成片质检脚本，可在本 Mode 内新增 `scripts/` 目录，并在对应指南中说明调用方式。

## 当前状态

本 Mode 由 `hbg-classical-poem-silk-video` 仓库吸收而来，其核心 workflow、Scene Ledger、中国画 DNA、锁定镜头与锚点机制、竖排毛笔字幕理念已完成源仓库验证。迁移到 `deep-video-director` 后改用关键帧驱动流程（`MiniMax-H3-Image` + `wan2.2-ti2v-5b`），并作为文档驱动的最小可行版本先行落地，待完成本 skill 内的真实作品验证后标记为已验证。
