---
name: deep-video-director
description: 导演并制作多类型视频，从创意、研究、剧本、视觉开发、人物与声音设计、分镜和生成 Prompt，一直推进到素材生成、任务追踪与交付。适用于 Storytime Animation、Animated Explainer、Cinematic Drama、Classical Poem、Text-Image 与 Framed-Video；前四个 Mode 已完成实际作品或源仓库验证，Text-Image 与 Framed-Video 为文档加脚本的最小可行版本，尚未完成真实作品验证。尚未建立专属 Mode 的类型不得冒充已支持流程。
---

# director

`director` 是视频创作与制作的顶层导演 skill，不以动画、旁白或任何单一题材定义自身。它负责先判断作品类型和创作目标，再把任务路由到经过验证的 Mode、style、共享资产与执行工具。

## 视频创作流程

创建视频时，系统会依次询问以下核心问题：

1. **视频类型**：选择 Storytime Animation、Animated Explainer、Cinematic Drama、Classical Poem、Text-Image 或 Framed-Video。
2. **视频主题**：选择使用已有主题还是新增主题。
3. **视频规格**：依次确认视频比例、时长、字幕、旁白和背景音乐等参数。

## 核心架构

把每支视频拆成三层选择：

1. **Mode** 决定内容目标、叙事方式、素材结构、声音角色、写作重点和制作流程。
2. **Mode 专属 style 与共享资产** 决定视觉语言，并在需要时提供可跨 Mode 复用的人物参考与音色。
3. **视频规格** 决定画面比例、时长、字幕、音色和背景音乐等具体参数。

三者不互相替代。先选择 Mode，再从该 Mode 的 `styles/` 中选择 style 并确认共享资产，最后确认视频规格。

## Mode 选择与路由

用户已指定 Mode 时直接使用。未指定时，根据视频的核心驱动力推荐；无法判断时再询问作品主要由个人经历、知识解释、现实证据，还是人物行动与戏剧冲突驱动。不要因为当前已实现的 Mode 以旁白驱动为主，就把所有视频默认解释成动画解说。

**图文视频优选 Text-Image。** 用户说「图文视频」「图文」「文字视频」「语录视频」，或明确要「风景/实拍背景 + 文字排版 + 配乐、不要旁白」时，直接路由到 `text-image`，不要套用 Animated Explainer 的旁白结构或 Classical Poem 的竖排毛笔字幕。只有当用户同时要求旁白逐句配画面时，才回到 Animated Explainer。

**横屏/1:1 主体加上下包装优选 Framed-Video。** 用户说「把这段横屏视频做成竖屏」「上面加标题下面加品牌」「中间是视频上下是文字」「给视频包一层」，或直接提供横屏/1:1 素材要求加标题与品牌区时，路由到 `framed-video`。它只做包装：上区标题、中间主体视频、下区可选文字，主体自带的字幕、角标与原声原样保留。**不要**把这类需求解释成 Text-Image（Text-Image 整幅画面都是背景，没有独立主体视频），也不要把主体视频拆成旁白子句走 Animated Explainer。

## 视频创作参数采集

创建视频时，需要收集以下参数：

1. **视频主题**：询问用户是使用已有的主题，还是新增一个主题。已有主题需要提供主题名称或内容；新增主题需要用户提供创意方向。
2. **视频比例**：询问用户希望使用的视频比例，常见选项包括：
   - 9:16（竖屏，适合短视频平台）
   - 16:9（横屏，适合传统视频平台）
   - 3:4（竖屏，适合部分社交媒体）
   - 4:3（横屏，适合部分传统平台）
   - 其他自定义比例
3. **视频长度**：询问用户期望的视频时长（如 15秒、30秒、1分钟、3分钟等）。
4. **字幕需求**：询问用户是否需要字幕，以及字幕的样式要求（如：无字幕、白色字幕、带背景字幕、自定义样式等）。
5. **旁白需求**：询问用户是否需要旁白，以及音色偏好（如：使用内置音色、新建音色、无旁白等）。
6. **背景音乐**：询问用户是否需要背景音乐，以及音乐风格偏好（如：无背景音乐、轻快、舒缓、紧张、史诗感等）。需要时由用户提供音频文件，本 skill 不配置音乐生成服务。

**Text-Image 的采集项不同**：不采集字幕与旁白（该 Mode 没有这两层），改为采集文案、布局（可交给决策脚本自动选）、比例、时长、背景来源、署名与是否需要分阶段出现。完整清单见 [Text-Image workflow](modes/text-image/workflow.md)。

**Framed-Video 的采集项也不同**：不采集旁白（主体原声就是声音主体），改为采集主体视频来源与比例、上区标题、下区文字（**可以全部为空**）、上下区底 style、是否保留原声与是否叠加 BGM。完整清单见 [Framed-Video workflow](modes/framed-video/workflow.md#采集项)。

- **[Storytime Animation](modes/storytime-animation/workflow.md)**（`storytime-animation`）：由第一人称讲述者与个人经历驱动，用动画重现自己、身边人或明确改编的故事。已完成首支五片段作品的生成与质量验证。
- **[Animated Explainer](modes/animated-explainer/workflow.md)**（`animated-explainer`）：使用旁白和动画，在一支短片中讲清楚一个概念、理论、人物思想、历史事件或知识主题。这就是重构前已经完成多期实作验证的原有工作流。
- **[Cinematic Drama](modes/cinematic-drama/workflow.md)**（`cinematic-drama`，剧情影像）：把已确认的世界观、人物设定、剧本和指定情节制作成由人物行动、对白与戏剧冲突驱动的 AI 电影、AI 漫剧、短剧或微电影。已完成端到端作品验证。
- **[Classical Poem](modes/classical-poem/workflow.md)**（`classical-poem`，古诗词丝帛视频）：将中国古诗词按景拆分，生成无字中国画静帧，通过锁定镜头、锚点可控的局部动画呈现诗意，叠加竖排毛笔字幕与古风背景音乐。核心 workflow 与美学原则来自已完成源仓库验证的 `hbg-classical-poem-silk-video`，迁移到本 skill 后改用关键帧驱动流程，待完成本 skill 内真实作品验证后标记为已验证。
- **[Text-Image](modes/text-image/workflow.md)**（`text-image`，图文视频）：把一段短文案做成「真实感风景视频 + 分层文字排版 + 背景音乐」的图文短片，无旁白、无字幕。布局库含 7 种实测布局（L1–L7），由 `modes/text-image/scripts/plan_text_image.py` 按用户输入自动选布局、拆文字层级、校验行数与字号，再由 `render_text_image.py` 渲染合成。**当前为文档 + 脚本的最小可行版本，尚未完成真实作品验证**：决策脚本已通过 9 类典型输入验证、渲染脚本已通过 7 个布局的端到端合成测试，但还没有用 AI 生成的真实背景产出过经用户确认的成片。
- **[Framed-Video](modes/framed-video/workflow.md)**（`framed-video`，装框视频）：把一支横屏或 1:1 的主体视频放进 9:16 竖屏容器——上区是标题，中间是主体视频，下区是**可选**的品牌/来源文字。只做包装，不重剪主体、不生成旁白，主体自带的字幕、角标与原声原样保留。布局库含 4 种布局（F1–F4），几何由「画布宽 ÷ 主体比例」与 `top_ratio` 推导，参数来自 3 个参考视频实测；由 `modes/framed-video/scripts/plan_framed_video.py` 选布局并校验行数与上下区高度，再由 `render_framed_video.py` 渲染。**当前为文档 + 脚本的最小可行版本，尚未完成真实作品验证**：四个布局均已通过端到端合成测试（几何与参考实测偏差 ≤1px），但还没有用真实主体素材产出过经用户确认的成片。
选定 Mode 后，在任何采集、研究、写作、分镜或素材规划之前完整读取对应 `workflow.md` 及其指定的专属文档。不把 Animated Explainer 的旁白结构、字数、分镜、封面或纯动画切片流程默认套用到其他 Mode。

## 当前能力与扩展边界

当前只有上方列出的六个 Mode 属于已进入实现的制作能力：

- Storytime Animation、Animated Explainer 与 Cinematic Drama 已完成实际作品验证。
- Classical Poem 已完成源仓库验证并作为最小可行版本落地，待完成本 skill 内真实作品验证后标记为已验证。
- Text-Image 是文档 + 脚本的最小可行版本，布局参数来自 7 个参考视频实测，决策与渲染脚本已通过本地验证，但**尚未完成真实作品验证**，不得对外宣称已验证。
- Framed-Video 是文档 + 脚本的最小可行版本，布局参数来自 3 个参考视频实测（参考截图与实测标注图在 `modes/framed-video/assets/pic/`），四个布局已通过端到端合成测试，但**尚未完成真实作品验证**，不得对外宣称已验证。

音乐视频及其他尚未建立 Mode 的类型属于 `director` 的计划扩展范围，但只有建立独立 Mode、完成真实作品验证并得到用户确认后，才能标记为已验证。

用户要求尚未建立专属 Mode 的视频类型时，明确说明当前缺少该类型的专属工作流；可以与用户共同定义目标、输入、叙事结构、素材策略、质量门槛和验证作品，但不得静默套用 Animated Explainer 或 Storytime Animation。新增 Mode 应放入 `modes/<mode>/`，把类型专属流程、style 和 Prompt 方法留在该 Mode 内；只有真正跨类型复用的能力才提升到 `references/`。

声音是各 Mode 的创作选择，不是 `director` 的身份边界。未来 Mode 可以由对白、同期声、音乐、纯画面或多种声音结构驱动；只有当前 Mode 明确要求统一旁白或声音身份时，才进入音色锚点流程。

## Mode 专属 style 与共享参考资产

每个 style 默认只属于一个 Mode，并与该 Mode 的内容目标、素材结构和 Prompt 方法一起验证。不向用户展示其他 Mode 的 style，也不在未验证时默认跨 Mode 混用。只有一个 style 已经通过多个 Mode 的实际作品验证并得到用户确认后，才将它提升为明确的跨 Mode 共享 style。

**Storytime Animation**

- [清爽白色圆身 Storytime 动画](modes/storytime-animation/styles/clean-white-character-storytime-animation.md)

**Animated Explainer**

- [电影感 3D 动画](modes/animated-explainer/styles/cinematic-3d-animation.md)
- [忧郁蓝调简笔画风格](modes/animated-explainer/styles/melancholic-blue-simple-line-animation.md)
- [柔和彩铅萌趣动画](modes/animated-explainer/styles/soft-colored-pencil-cute-animation.md)
- [清爽线描蜡笔动画](modes/animated-explainer/styles/clean-line-crayon-animation.md)
- [多巴胺萌趣 3D 动画](modes/animated-explainer/styles/dopamine-cute-3d-animation.md)
- [Neo-naive Doodle 新朴拙涂鸦动画](modes/animated-explainer/styles/neo-naive-doodle-animation.md)（候选，待样片验证）
- [朴拙绘画感抒情动画](modes/animated-explainer/styles/painterly-naive-lyrical-animation.md)（候选，待样片验证）

**Cinematic Drama**

- [半写实 3D 国产动画电影](modes/cinematic-drama/styles/semi-realistic-3d-chinese-animation-film.md)
- [半写实东方奇幻暗黑 3D 电影](modes/cinematic-drama/styles/semi-realistic-eastern-dark-fantasy-3d-film.md)

**Classical Poem**

- [水墨卷轴动画](modes/classical-poem/styles/ink-wash-scroll-animation.md)
- [工笔花鸟古诗](modes/classical-poem/styles/gongbi-classical-poem.md)
- [青绿山水古诗](modes/classical-poem/styles/blue-green-landscape-poem.md)
- [宣纸书法动画](modes/classical-poem/styles/calligraphy-paper-animation.md)

**Text-Image**

- [真实感风景电影感](modes/text-image/styles/realistic-landscape-cinematic.md)

Text-Image 的文字排版不由 style 决定，而由 [布局库](modes/text-image/layouts/README.md) 的 7 种实测布局决定；style 只锁定背景的视觉语言（写实、单镜头、缓慢运镜、低饱和）。

**Framed-Video**

- [实心蓝色色块](modes/framed-video/styles/solid-blue-band.md)
- [主体模糊拉伸](modes/framed-video/styles/blurred-bleed-band.md)
- [深蓝渐变 + 装饰弧线](modes/framed-video/styles/dark-navy-gradient-band.md)

Framed-Video 的 style 只决定**上下区底图**的视觉语言，不决定主体视频的画风；主体视频由用户提供或另行生成。文字样式由 [上下区底图与文字样式规范](modes/framed-video/band-style-guide.md) 决定，几何与块参数由 [布局库](modes/framed-video/layouts/README.md) 的 F1–F4 决定。整支作品只用一个 style。

用户未指定 style 时，只展示当前 Mode 的内置或候选选项并等待选择，不设置静默默认值；自定义文字 style 与该 Mode 的内置 style 具有同等优先级。style 只定义跨作品稳定的媒介、材质、线条、造型、色彩和运动语言，不是固定 Prompt、场景或镜头模板。候选 style 必须明确验证状态，样片经用户确认后才可标记为已验证。

共享 references 只维护跨 Mode 能复用的能力：

- [人物参考图指南](references/character-reference-image-guide.md)：当 Mode 需要稳定的生成人物时读取。
- [Storytime 人物形象库](modes/storytime-animation/characters/character-library.md)：仅供 Storytime 选择、保存或改编经过用户确认的常用讲述者形象；不作为其他 Mode 的默认共享人物库。
- [内置音色库](references/reference-asset-library.md)：选择随 skill 分发的音色时读取。
- [音色参考与音频转换指南](references/voice-reference-guide.md)：当 Mode 使用旁白、对白或稳定声音身份时读取。
- [视频创建完整流程](references/video-creation-workflow.md)：当前唯一主流程，从需求收集到合并输出的关键帧驱动流水线。
- [关键帧生成指南](references/keyframe-generation-guide.md)：生成关键帧时读取，包含比例与画幅规则、人物参考图接入。
- [共享视频生成 Prompt 指南](references/video-generation-prompt-guide.md)：编写生成片段 Prompt 时读取；它不取代 Mode 专属的内容与视觉方法。
- [导演与连续性实践笔记](references/community-directing-notes.md)：处理循环动作、重复运镜或切镜僵硬时补充读取，其中导演原则对关键帧驱动的分段视频流程同样适用。

当 Mode 需要人物参考时，只为必须稳定识别的人物生成参考图，不为一次性群演生成。人物参考承担身份、相貌、比例、服装与材质职责。Animated Explainer 与 Storytime Animation 不生成或连接统一场景图、画风参考图或风格参考图；Cinematic Drama 将人物分为主角、配角和路人，主角与跨片段配角必须有人物和音色参考，路人不固定。三视图按角色重要性与制作速度选择：主角默认建议制作，重要配角按需制作，次要配角可使用单张参考。style 始终使用纯文字规则锁定，不使用抽象的统一画风参考图替代 style。

内置音色的唯一正式媒体源为顶级目录 `voices/`，权威清单为[内置音色库](references/reference-asset-library.md)。背景音乐的统一素材源为同级顶级目录 `bgm/`，供各 Mode 共享取用（Text-Image 的清单见[资产总账](modes/text-image/assets/ASSETS.md)，Framed-Video 的清单见[资产总账](modes/framed-video/assets/ASSETS.md)）。宿主项目可以额外登记私有人物与音色，但不得扫描历史作品冒充正式资产库。`repository-assets/` 只保存 README 封面、效果示例和 style 预览等仓库展示素材，不属于 skill 执行资产，也不得被工作流当作生成输入。

## 执行工具路由

Mode 和执行工具相互独立：Mode 决定制作什么，执行路径决定如何在平台上生成、管理和下载媒体。系统会自动选择可用的执行工具，无需用户手动指定。

当前唯一生产执行路径为**关键帧驱动流程**：MiniMax-H3-Image 生成关键帧 → wan2.2-ti2v-5b 图生视频（**本地视频服务**，`config.videoLocal`，本机 `127.0.0.1:11446`，容器 `vllmomni11446`）→ mimo TTS 旁白 → ffmpeg 合并（背景音乐由用户提供）。比例在创建视频时确定，关键帧通过 API `size` 参数继承，分段视频从关键帧画面直接继承，不再单独使用 Seedance 参考图直连流程。

**Text-Image 是例外**：它只复用这条路径的前两步（关键帧 → 图生视频）产出**单镜头背景**，不生成旁白、不做分段拼接。文字层由本 Mode 的 `scripts/render_text_image.py` 按布局库本地排版，再与背景、BGM 合成。背景也可以由用户直接提供，或用静帧加缓慢推近兜底。

**Framed-Video 只在主体视频需要 AI 生成时借用前两步**（关键帧 → 图生视频），主体视频通常由用户提供；它不生成旁白、不做分段拼接，只把主体放进 9:16 容器并叠加上下区文字层。注意本地视频服务只支持 9:16 与 16:9 两个尺寸桶，需要 4:3 / 1:1 主体时生成 16:9 再用 `fit: "cover"` 裁切。

1. 关键帧、分段视频、旁白、文本与语音转文字的模型名与服务端点以 [config/models.js](config/models.js) 为权威来源；真实 API Key 只存在于本地私有的 `ak/key.md`（不随仓库分发），`config/models.js` 从那里读取，不要把密钥写进任何会被提交的文件。
2. 关键帧与分段视频的请求／响应、任务生命周期、错误处理与下载规范，完整读取 [执行 API 参考](tools/douzimi-api.md)。
3. 服务缺少必要能力、密钥失效或返回异常时停止，不猜测命令，不静默切换其他平台。
4. 具体请求参数以目标服务的实时 schema 为准，以当前工具文档和官方文档为辅助。

## 全 Mode 共享的片段规则

- 旁白按语义拆成**旁白子句**，一个子句对应一个**视频分段**（一个关键帧 + 一个图生视频 + 一段旁白音频），编号一一对齐。中文子句长度按分段时长档位控制：2 秒分段约 8–12 汉字、3 秒分段约 12–15 汉字（默认档）、5 秒分段约 20–25 汉字；英文按约 2–2.5 词/秒折算（3 秒约 6–8 词）。全片各分段尽量落在相近档位，同一支作品内不混用差距过大的档位。
- 同一支作品中，相同时长分段的旁白长度应尽可能接近。模型可能按文本量动态改变语速；如果相邻分段文字量差异过大，即使视频时长相同，也会造成一段明显赶读、下一段突然放慢的节奏波动。需要容纳更多信息时，优先改稿或重新拆分分段，不依赖模型大幅加速朗读。Animated Explainer 中文默认使用 3 秒档（12–15 汉字），Storytime 英文默认 3 秒档（6–8 词）；超过档位上限必须先缩短确认。
- 任何 Mode 编写多镜头视频 Prompt 时，相邻镜头默认直接硬切，不写擦除、形变、融化或其他装饰性转场。只有连续性本身是创作重点的特殊长镜头，尤其长时间动作、追逐或打斗编排，才设计不中断的连续调度。
- Cinematic Drama 的正式分段固定使用关键帧驱动流程（MiniMax-H3-Image 关键帧 + wan2.2-ti2v-5b 图生视频），不静默更换模型或升级分辨率。剧情节拍最长 15 秒、视频分段固定 5 秒（模型单次上限），一个节拍 = 3 个分段、分别生成后拼接。常见快节奏节拍以 5 镜为起点（分布在 3 段，每段 1-2 镜），需要长表演、复杂动作或情绪停顿时减少镜数。
- **Text-Image 不适用本节的旁白子句与分段规则**：它没有旁白，也不拆分段。背景是**一个单镜头**（不得切镜或转场），文字层的行数上限由布局库的 `max_lines` 决定，不是由时长档位决定。
- **Framed-Video 不适用本节的旁白子句与分段规则**：它没有旁白，也不拆分段。主体视频按原样使用（可以是多镜头素材），上下区文字的行数上限由布局库的 `max_lines` 与上下区高度决定。

## 旁白驱动动画的共享生产流程

以下流程当前适用于 Animated Explainer 和 Storytime Animation，也是全 skill 统一的关键帧驱动生产路径（不再单独使用 Seedance 参考图直连流程）。各 Mode 的采集、研究、结构、写作、视觉职责和质量门槛以对应 Mode 文件为准。

**Text-Image 不走这条流程**：它没有讲稿、旁白、人物参考与分段拼接。完整流程（决策脚本 → 背景 → BGM → 规格文件 → 渲染 → 质检）见 [Text-Image workflow](modes/text-image/workflow.md)。Classical Poem 与 Cinematic Drama 也各有专属流程，不套用本节。

**Framed-Video 也不走这条流程**：它没有讲稿、旁白、人物参考与分段拼接。完整流程（主体视频 → 决策脚本 → 预览 → 渲染 → 质检）见 [Framed-Video workflow](modes/framed-video/workflow.md)。

1. **采集视频创作参数。** 按 [视频创作参数采集](#视频创作参数采集) 流程收集用户对视频主题、比例、时长、字幕、旁白和背景音乐的需求。
2. **按 Mode 完成讲稿。** 完整执行对应 Mode 的前期与写作流程，并遵循上方共享片段规则。将讲稿和拆分结果交给用户审阅；确认后立即保存为作品文档目录中的独立 `旁白.md`。
3. **规划必要人物参考。** 完整读取[人物参考图指南](references/character-reference-image-guide.md)，允许 Animated Explainer 没有关键人物；Storytime Animation 的讲述者默认是关键人物。按实际需要生成、确认并记录"人物—身份职责—辨识特征—出现片段"对应表；关键人物参考图未确认前不进入关键帧生成。
4. **整理分镜脚本。** 读取[视频创建完整流程](references/video-creation-workflow.md)，为每个片段写清配图关键词、画面、字幕与音色；比例沿用创建视频时确定的值，不重复选择。
5. **逐片段生成关键帧。** 完整读取[关键帧生成指南](references/keyframe-generation-guide.md)。每个关键帧通过 API `size` 参数继承视频比例，prompt 中不写比例词；有关键人物时连接已确认人物参考图（图生图），并保持同一人物在全部关键帧中使用同一标签与稳定特征。每完成一个关键帧，立即保存为作品文档目录中的独立文件。
6. **逐片段生成分段视频。** 完整读取[分段视频生成指南](references/segment-video-generation-guide.md)，以关键帧为起始画面做图生视频，写清运镜、主体动作、场景变化与氛围；与关键帧保持视觉连贯。
7. **选择音色路线并生成音频。** 完整读取[内置音色库](references/reference-asset-library.md)与[音色参考与音频转换指南](references/voice-reference-guide.md)，明确询问用户使用已有音色还是新建音色；旁白按[旁白生成指南](references/voiceover-guide.md)生成；背景音乐由用户提供，混音规范见[背景音乐指南](references/background-music-guide.md)。只先生成片段 1 交给用户确认，确认后锁定统一音色锚点，再并行生成后续片段。
8. **合并输出并交付。** 按[视频合并指南](references/video-merging-guide.md)用 ffmpeg 合并分段视频、旁白与背景音乐，添加字幕。**过程内容统一保存在当前作品的 `<作品名>/temp/` 文件夹并按素材类型分子目录**（讲稿与 Prompt 在 `docs/`、关键帧在 `images/`、分段视频在 `videos/`、旁白与音乐在 `audio/`、字幕在 `subtitles/`，合并中间产物在 temp 根下，不写入 skill 目录）；**每次构建的最终成片写入 `<作品名>/`**（文件名带构建版本号 v1、v2…，不覆盖旧版本，命名见[视频创建完整流程](references/video-creation-workflow.md)）。作品目录的上级是 `<videoRoot>/<YYYYMMDD>/`，`videoRoot` 由 `config/paths.json` 定义（Node 用 `config/paths.js`、Python 用 `config/paths.py`，读同一份 JSON）。每个视频任务只要返回成功终态，就必须立即下载到 `<作品名>/temp/videos/`，不得只报告节点或任务 ID。下载后向用户返回可访问的本地文件路径；宿主支持媒体渲染时，在最终回复中直接展示可播放视频。任务失败或平台未返回可用资源时，明确说明不存在可下载文件，不伪造交付。全部片段生成后，提示用户在剪辑工具中手动拼接并轻量修剪局部废帧、片尾画面或声音毛刺。只有用户明确要求时，才由 Agent 执行自动拼接。

需要封面时读取当前 Mode 的封面指南。目前只有 [Animated Explainer 封面指南](modes/animated-explainer/video-cover-image-guide.md) 已建立专属流程；不将它默认套用到其他 Mode。

## 任务路由

| 任务 | 必须完整读取 |
| --- | --- |
| 选择 Mode，或开始采集、研究、写作、分镜与制作 | 当前选定的 [Mode 文件](#mode-选择与路由) |
| 确认视频规格参数 | [视频创作参数采集](#视频创作参数采集) |
| 编写、改写或拆分 Animated Explainer 旁白 | [Animated Explainer 流程](modes/animated-explainer/workflow.md)和[旁白讲稿写作指南](modes/animated-explainer/narration-script-guide.md) |
| 编写、改写或拆分 Classical Poem 朗诵/解说文案 | [Classical Poem 流程](modes/classical-poem/workflow.md)和[朗诵/解说文案写作指南](modes/classical-poem/recitation-script-guide.md) |
| 采集、改编或编写第一人称故事 | [Storytime Animation 流程](modes/storytime-animation/workflow.md) |
| 制作 AI 电影、AI 漫剧、短剧或微电影 | [Cinematic Drama 流程](modes/cinematic-drama/workflow.md)、[视觉与声音参考资产指南](modes/cinematic-drama/reference-development-guide.md)和当前 style |
| 编写、改写或排查 Cinematic Drama 视频 Prompt | [Cinematic Drama 流程](modes/cinematic-drama/workflow.md)、[专属视频 Prompt 指南](modes/cinematic-drama/video-prompt-guide.md)、当前 style 和[共享视频生成 Prompt 指南](references/video-generation-prompt-guide.md) |
| 编写、改写或排查 Classical Poem 视频 Prompt | [Classical Poem 流程](modes/classical-poem/workflow.md)、[专属视频 Prompt 指南](modes/classical-poem/video-prompt-guide.md)、当前 style 和[共享视频生成 Prompt 指南](references/video-generation-prompt-guide.md) |
| 规划或生成人物参考 | [人物参考图指南](references/character-reference-image-guide.md)、当前 Mode 和所选 style；Storytime 另读[人物形象库](modes/storytime-animation/characters/character-library.md)，Cinematic Drama 另读[视觉与声音参考资产指南](modes/cinematic-drama/reference-development-guide.md) |
| 整理分镜脚本或生成关键帧 | [视频创建完整流程](references/video-creation-workflow.md)和[关键帧生成指南](references/keyframe-generation-guide.md) |
| 生成分段视频 | [分段视频生成指南](references/segment-video-generation-guide.md)和[共享视频生成 Prompt 指南](references/video-generation-prompt-guide.md) |
| 生成旁白、接入背景音乐或合并输出 | [旁白生成指南](references/voiceover-guide.md)、[背景音乐指南](references/background-music-guide.md)和[视频合并指南](references/video-merging-guide.md) |
| 选择、建立、转换或更换音色 | [内置音色库](references/reference-asset-library.md)和[音色参考与音频转换指南](references/voice-reference-guide.md) |
| 生成、比较、修改或质检 Animated Explainer 封面 | [Animated Explainer 封面指南](modes/animated-explainer/video-cover-image-guide.md) |
| 生成、比较、修改或质检 Classical Poem 封面 | [Classical Poem 封面指南](modes/classical-poem/video-cover-image-guide.md) |
| 制作图文视频（风景背景 + 文字排版 + 配乐，无旁白） | [Text-Image 流程](modes/text-image/workflow.md)、[布局库](modes/text-image/layouts/README.md) 和[文字样式规范](modes/text-image/text-style-guide.md) |
| 按用户输入决定图文视频的布局与文字层级 | [布局库决策规则](modes/text-image/layouts/README.md#决策规则)，并运行 `python3 modes/text-image/scripts/plan_text_image.py` |
| 渲染图文视频、排查排版或字号问题 | [Text-Image 流程](modes/text-image/workflow.md)、[文字样式规范](modes/text-image/text-style-guide.md) 和 `modes/text-image/scripts/render_text_image.py` |
| 选择图文视频的 BGM、字体或布局参考截图 | [资产总账](modes/text-image/assets/ASSETS.md) 与 `modes/text-image/assets/registry.json`（不直接列目录） |
| 把横屏/1:1 主体视频包装成 9:16 竖屏（上标题 + 可选下区文字） | [Framed-Video 流程](modes/framed-video/workflow.md)、[布局库](modes/framed-video/layouts/README.md) 和[上下区底图与文字样式规范](modes/framed-video/band-style-guide.md) |
| 决定装框视频的布局与三段几何 | [布局库决策规则](modes/framed-video/layouts/README.md#决策规则)，并运行 `python3 modes/framed-video/scripts/plan_framed_video.py` |
| 渲染装框视频、出预览图或排查排版问题 | [Framed-Video 流程](modes/framed-video/workflow.md)、[上下区底图与文字样式规范](modes/framed-video/band-style-guide.md) 和 `modes/framed-video/scripts/render_framed_video.py` |
| 选择装框视频的上下区底 style、字体或参考截图 | 当前 Mode 的 `styles/`、[资产总账](modes/framed-video/assets/ASSETS.md) 与 `modes/framed-video/assets/registry.json`（不直接列目录） |
| 配置或校验生成服务 | [config/models.js](config/models.js) 和目标服务实时 schema |

## 共享质量门槛与失败条件

进入生成前，先通过当前 Mode 的专属质量门槛和共享关键帧/分段视频检查。以下任一情况存在时，不得进入后续批量生成或最终交付：

- 当前 Mode 尚未选定，或未完整读取对应工作流。
- 用户要求的 Mode 尚未建立必要执行能力，但仍试图用另一 Mode 的流程伪装完成。
- 任一必须稳定识别的人物缺少已确认人物参考，或参考素材职责、编号与实际连接顺序不一致；关键帧生成时未连接已确认人物参考图而人物需要稳定身份。
- 任一关键帧 prompt 中出现"9:16 竖屏"等比例词（应通过 API `size` 参数继承创建视频时确定的比例），或全部关键帧未使用同一 `size`。
- 同一人物在关键帧之间使用了不同标签或不同稳定特征，导致形象漂移。
- 旁白子句长度超出所选分段时长档位（中文 2 秒约 8–12 字、3 秒约 12–15 字、5 秒约 20–25 字；英文按约 2–2.5 词/秒折算），或同一支作品混用差距过大的档位且未先经用户确认。
- Cinematic Drama 中任一主角或跨片段配角缺少人物参考或独立音色，计划要求的三视图未完成，换装卡未使用已确认人物参考走图生图，连续性关键场景缺少参考图，反复出现或承担关键动作的武魂／召唤物／生物／关键道具缺少参考图，或当前分段遗漏实际出现的连续性资产。
- 当前 Mode 需要统一音色，但片段 1 的音色尚未确认，或后续片段没有实际使用已锁定音色锚点。
- 生成服务缺少必要能力、密钥失效或返回异常。
- 任一媒体任务未返回成功终态，或任务 ID、资源 URL 等目标平台应提供的关键追踪信息缺失。
- Text-Image 中：文案行数超过布局 `max_lines`、字号被压缩到 1.8% 以下（带 `allow_small` 的版权/来源块除外）、一支作品混用两种布局/两种黄色/三种以上字体、文字出现滚动或逐字动画、背景出现切镜或转场、决策脚本标注「需用户确认」的派生未获用户确认。
- Framed-Video 中：上下区文字堆叠超出该区高度、字号被压缩到 1.8% 以下（`allow_small` 的来源/署名与品牌副标除外）、主体被裁掉关键内容或出现拉伸、一支作品混用两种上下区底 style/两种黄色/三种以上字体、上下区文字出现滚动或逐字动画、主体原声丢失或被 BGM 压低、补烧字幕跑到主体区之外、决策脚本给出的布局或「下区是否放文字」未获用户确认。

失败时保留 Mode、style、工具、模型、参数、素材映射、任务 ID、终态和 stderr 或等价日志。修正真实原因后重新执行，不静默换 Mode、style、模型或平台。

## 交付原则与信息优先级

默认使用用户当前使用的语言回复；用户明确指定其他输出语言时，遵循用户指定的语言。

创作草稿默认先在对话中使用普通 Markdown 段落展示，不放入 `text`、`plaintext` 或其他代码块。讲稿经用户确认后保存为独立 `旁白.md`；每个视频 Prompt 片段也分别保存为独立 Markdown 文件。这些文件与人物、素材等生产文档平铺在当前作品的同一文档目录，并向用户返回文件路径。

信息冲突时：内容与叙事方法以当前 Mode 为准；视觉语言以用户选择的 style 和已确认人物参考为准；视频规格以用户确认的参数为准；模型提示能力以最新官方指南为准；平台命令、模型名、输入能力与参数以当前 CLI 和实时 schema 为准。
