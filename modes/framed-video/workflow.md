# Framed-Video（装框视频）

## 核心目标

把一支**横屏或 1:1 的主体视频**放进 **9:16 竖屏容器**：上方是标题区，中间是主体视频，下方是可选的品牌/来源文字区。
本 Mode 只做「包装」：不重剪主体、不改主体内容、不生成旁白，主体自带的字幕、角标、人名条原样保留。

典型用途：把横屏访谈、解说、课程、发布会片段二次包装成竖屏短视频，加上标题和品牌信息。

## 与其它 Mode 的边界

| 内容 | 归属 |
| --- | --- |
| 竖屏容器 + 上下文字包装 + 中间横屏/1:1 主体视频 | **本 Mode** |
| 整幅画面都是背景，文字压在画面上（无主体视频） | Text-Image |
| 旁白驱动、逐句配画面 | Animated Explainer |
| 第一人称讲述、人物重现 | Storytime Animation |
| 人物行动、对白、戏剧冲突 | Cinematic Drama |
| 古诗词 + 中国画静帧 + 竖排毛笔字幕 | Classical Poem |

用户说「横屏视频加上下标题做成竖屏」「把这段视频包一层」「上面标题下面品牌，中间是视频」时优先使用本 Mode。

## 必须读取

开始前完整读取：

- [方案库](schemes/README.md)与目标方案说明（`schemes/H1-国产历史剧.md`）——**先看有没有现成方案**
- [布局库](layouts/README.md)（含几何公式与决策规则）与目标布局说明（`layouts/F1–F4`）
- [上下区底图与文字样式规范](band-style-guide.md)
- 选定的 [上下区底 style](styles/)（`solid-blue-band` / `blurred-bleed-band` / `dark-navy-gradient-band`）
- [资产总账](assets/ASSETS.md)（需要字体或参考截图时）

主体视频需要 AI 生成时，再读取主 skill 的：

- [关键帧生成指南](../../references/keyframe-generation-guide.md)
- [分段视频生成指南](../../references/segment-video-generation-guide.md)
- [执行 API 参考](../../tools/douzimi-api.md)

## 采集项

本 Mode 不采集旁白（主体原声就是声音主体），采集项是：

1. **主体视频**：由用户提供，还是 AI 生成？比例是 16:9 / 4:3 / 3:2 / 1:1？
2. **上区文字**：主标题、副标题（最多各 2 行）。
3. **下区文字（可选）**：品牌标识（文字或图片）、标识副标、标语、来源/署名。**可以全部为空。**
4. **上下区底 style**：实心蓝 / 深蓝渐变 / 主体模糊拉伸。
5. **声音**：保留主体原声（默认）？是否叠加背景音乐？
6. **字幕**：主体自带字幕直接保留；需要补字幕时由用户提供 srt/ass。
7. **画布**：默认 9:16（1080×1920）；需要 720×1280 时显式指定。

## 完整制作流程

1. **确认主体视频。** 用户提供就直接用。AI 生成时先出关键帧再图生视频（参考主 skill 的关键帧与分段视频指南）。
   **注意**：本地视频服务只支持 9:16 与 16:9 两个尺寸桶（实际对齐到 704×1280 / 1280×704）。
   需要 4:3 或 1:1 主体时，生成 16:9 片段再用 `fit: "cover"` 居中裁切；不要直接向服务请求 1:1。

2. **选方案与布局并校验。**

   先看 [方案库](schemes/README.md)：有现成方案就用方案的脚本出片——
   **H1 国产历史剧**只做包装；**H2 文字解说**在包装之上再加一层「我的解说」；
   **H4 年代怀旧剧**是 H1 的变体（年代/怀旧题材老剧集，源片无台标、感悟只谈生活情感、
   批量出片用小体积编码）。
   方案已经把文案规则、字幕样式、BGM 音量、台标擦除都定好了：

   ```bash
   cd modes/framed-video
   python3 scripts/cues_wordlevel.py --plan <plan.json> --no 108 \
     --asr-dir <ASR稿目录> --src-dir <主体目录> --out /tmp/cues_108.json
   python3 scripts/render_scheme.py --scheme schemes/H1-国产历史剧.json \
     --plan <plan.json> --no 108 --outdir <输出目录> --cues /tmp/cues_108.json
   ```

   没有现成方案时，按下面的通用流程选布局：

   ```bash
   # 方案二（H2 文字解说）：先生成解说配音，再出片
   python3 modes/framed-video/scripts/tts_narration.py \
       --plan <plan.H2.json> --outdir <解说目录>
   python3 modes/framed-video/scripts/render_scheme_narration.py \
       --scheme modes/framed-video/schemes/H2-文字解说.json \
       --plan <plan.H2.json> --outdir <输出目录> --narration-dir <解说目录>

   # 产物目录：<videoRoot>/<YYYYMMDD>/<作品名>/（videoRoot 见 config/paths.json）
   python3 modes/framed-video/scripts/plan_framed_video.py \
     --subject <作品名>/temp/videos/主体.mp4 --aspect auto \
     --title "主标题" --subtitle "副标题" \
     --brand "标识" --brand-sub "副标" --tagline "标语" --credit "来源" \
     --work 作品名 --spec <作品名>/temp/spec.json
   ```

   脚本按文字字段推荐布局、推导三段几何、用真实字体校验行数与上下区高度，并写出骨架规格。
   **把推荐结果给用户确认**，尤其是布局选择与「下区到底放不放文字」。
   出一类新的片子时，**新建一个方案**（`schemes/<id>.json` + 说明），
   不要去改已有方案——方案是「一整类片子的规格」，改一个等于把它出过的片子都改了。

   **要做「我的解说」就用 H2**（不必新写一套流程）：主体照常播，播到需要解释的
   地方插一段解说，解说配黄字字幕压在主体原字幕的位置上把原字幕盖住；
   画面可以定住（拍照）、换成照片、换成别的视频，也可以照常播（overlay）。
   完整流程见 [H2 文字解说](schemes/H2-文字解说.md)。

3. **补全规格文件。** 骨架里 `subject.path`、`bgm`、`output` 是空的，补上即可。字段说明见下方[规格字段](#规格字段)。

4. **出版面预览。**

   ```bash
   python3 modes/framed-video/scripts/render_framed_video.py <作品名>/temp/spec.json --preview 2.0
   ```

   预览是单张 PNG（`temp/预览-<布局>-<秒>.png`），用来看上下区比例、标题是否装得下、颜色是否协调。
   **预览确认后再合成视频**，不要直接出片。

5. **渲染成片。**

   ```bash
   python3 modes/framed-video/scripts/render_framed_video.py <作品名>/temp/spec.json
   ```

   渲染器会校验字号下限、字体数量、黄色数量、行数上限与上下区高度，任一不满足直接报错退出。

6. **质检。** 抽帧检查：主体是否被裁掉关键内容（`cover` 会裁边）、上下区文字是否可读、标题是否压到主体、
   模糊底是否跟着主体闪烁、时长与音轨是否正常、首尾淡入淡出是否符合预期。

7. **交付。** 成片写入 `<作品名>/<作品名>-成片-vN.mp4`（版本号递增，不覆盖旧版本），过程文件留在 `<作品名>/temp/`。
   向用户返回本地路径，宿主支持媒体渲染时直接展示。

## 规格字段

| 字段 | 说明 |
| --- | --- |
| `work` | 作品名，决定产物目录 `<videoRoot>/<YYYYMMDD>/<work>/` |
| `layout` | `F1` / `F2` / `F3` / `F4` |
| `canvas.ratio` | 画布比例，本 Mode 固定 `9:16` |
| `canvas.width` / `height` | 画布像素；省略时取 `9:16` 默认 1080×1920 |
| `canvas.fps` | 省略时沿用主体视频帧率（避免音画错位） |
| `duration` | 成片时长；省略时取主体视频全长 |
| `subject.path` | 主体视频路径（绝对路径，或相对「作品 temp 目录 → 作品目录 → 当前工作目录」） |
| `subject.aspect` | `16:9` / `4:3` / `3:2` / `1:1` / `auto`（auto 夹在 1.0–1.78） |
| `subject.fit` | `cover`（默认，缩放后居一裁切）/ `contain`（完整放入并补边） |
| `subject.start` | 从主体视频第几秒开始取 |
| `subject.delogo` | 擦除主体水印/台标：`"x=1220:y=50:w=172:h=74"`（按**源片原始坐标**）或这种字符串的数组；不写则保留水印 |
| `subject.duration` | 主体截取时长（秒）；缺省取 `duration` |
| `subject.keep_audio` | 是否保留主体原声，默认 `true` |
| `subject.audio_volume` | 主体原声音量，默认 `1.0` |
| `band.style` | `solid` / `gradient` / `blur`；其余 `band.*` 参数见 [样式规范](band-style-guide.md) |
| `text.*` | 上区 `title` / `subtitle`；下区 `brand` / `brand_sub` / `tagline` / `credit`，全部可空 |
| `brand_image` | 品牌标识图片（PNG 带透明通道），优先于 `text.brand` |
| `subtitles.path` | 需要补烧的 srt/ass，只烧在主体区 |
| `subtitles.force_style` | libass 样式串，例如 `FontName=Noto Sans CJK SC,FontSize=18` |
| `subtitles.speech_driven` | `true` 时字幕**只在有人说话时出现**：按语音分段逐句出、无声处留空 |
| `bgm.path` / `bgm.volume` | 可选背景音乐与音量（默认 0.2） |
| `fade.video_in` / `video_out` | 成片首尾画面淡入淡出秒数 |
| `fade.audio_in` / `audio_out` | 音频淡入淡出秒数 |
| `text_fade.start` / `duration` | 整块文字延迟淡入；`duration: 0` 表示全程静止 |
| `overrides` | 按块覆盖布局参数，例如 `{"title": {"size_pct": 3.8}}` |
| `layout_overrides` | 覆盖布局级参数，例如 `{"top_ratio": 0.5, "band": {"style": "blur"}}` |
| `output` | 成片路径；省略时自动取 `<work>-成片-vN.mp4`（版本号递增，不覆盖） |

## 声音

- **默认保留主体原声**（`subject.keep_audio: true`，`audio_volume: 1.0`）。主体就是访谈/解说时，原声就是内容。
- 需要背景音乐时从技能根目录 `bgm/` 选或由用户提供，`bgm.volume` 默认 0.2，渲染器用 `amix` 叠加且不做响度归一（`normalize=0`），避免原声被压低。
- 本 Mode **不生成旁白**。需要旁白时那是另一个 Mode 的事。

## 字幕

- 主体视频自带的字幕原样保留在主体区内。
- 主体没有字幕而用户需要时，用 `subtitles.path`（srt / ass）烧录；字幕**只烧在主体区**，不会跑到上下区。
  可用 `subtitles.force_style` 传 libass 样式串（例如 `FontName=Noto Sans CJK SC,FontSize=18`）。

## 实测偏差

渲染结果与参考视频实测值的偏差（Noto Sans CJK Bold 渲染，1080×1920 画布，F2 布局）：

| 元素 | 参考实测 | 本渲染 | 偏差 |
| --- | --- | --- | --- |
| 主体区上边界 | 475px | 475px | 0 |
| 主体区下边界 | 1222px | 1222px | 0 |
| 副标题墨迹底 | 438px | 437px | 1px（0.05% H） |
| 标识墨迹顶 | 1285px | 1284px | 1px（0.05% H） |
| 主标题墨迹顶 | 265px | 248px | 17px（0.89% H） |

标题偏高来自字体差异：参考视频用的是字面更紧的粗黑体，Noto Sans CJK Bold 的墨迹更高，
而上区文字堆叠是贴底对齐的，所以高度差全部累积到最上面一行。**几何与贴底位置是准确的，行内位置随字体变化。**
换成与参考相同的字体即可消除；换字体时不要靠改 `pad_pct` 去凑像素。

## 质量门槛与失败条件

以下任一存在时不得交付：

- 主体视频被裁掉关键内容（人物面部、字幕条、角标）或主体出现拉伸变形。
- 上区文字堆叠超出上区高度，或下区文字压进主体区。
- 字号被压缩到 1.8% 以下（`allow_small` 的来源/署名与品牌副标除外）。
- 一支作品混用两种上下区底 style、两种黄色或三种以上字体。
- 上下区文字出现滚动、弹跳、逐字或逐行动画。
- 上下区底图（尤其 `blur`）在剪辑点闪烁或与主体明显不同源。
- 主体原声丢失、错位，或加了 BGM 后原声被明显压低。
- 补烧的字幕跑到主体区之外，或与主体自带字幕重叠。
- 实际输出不是 9:16，或主体区出现黑边/拉伸（`contain` 的补边除外）。
- 决策脚本给出的布局或「下区是否放文字」没有经过用户确认。

失败时保留规格文件、文字层 PNG、底图 PNG 与 ffmpeg 报错，修正真实原因后重新渲染；不静默换布局、换 style 或改文案。

## 目录结构

```
modes/framed-video/
├── workflow.md                        # 本文件
├── band-style-guide.md                # 上下区底图与文字样式规范
├── layouts/                           # 布局库（README + F1–F4 + layouts.json）
├── styles/                            # 上下区底 style
│   ├── solid-blue-band.md
│   ├── blurred-bleed-band.md
│   └── dark-navy-gradient-band.md
├── assets/
│   ├── ASSETS.md                      # 资产总账（扫描生成）
│   ├── registry.json                  # 机器可读清单（扫描生成）
│   ├── font/                          # 本 Mode 专属字体（可选；共享字体在技能根 font/）
│   └── pic/                           # 参考截图（3 个参考视频的全帧/三段裁切/实测标注）
├── scripts/
│   ├── plan_framed_video.py           # 决策层：选布局、推导几何、校验行数与高度
│   ├── render_framed_video.py         # 渲染：底图 + 主体 + 文字层 + 声音
│   ├── scan_assets.py                 # 扫描资产并重写清单
│   └── _fv_common.py                  # 共享工具（几何、字体、换行、文字精灵、底图）
└── templates/spec.example.json        # 规格示例
```

## 批量生产（系列化短片）

一支一支做之外，本 Mode 也用于成批产出同一题材的系列短片（例：《东周列国·春秋篇》
拆成 300 支竖屏名句片）。批量时的要点：

1. **选段要按「窗口」而不是「句子」**：名句常被切段切碎，按 60–180 秒的连续语段取，
   再在窗口内挑出可独立成立的那一句做标题与文案。
2. **同集条目之间不能时间重叠**，并且留出间隔，否则成片会看起来重复。
3. **字幕必须贴语音**：时间戳取自 ASR 的词级/句级时间戳，文字取自更准的那一份转写；
   两者按「字符按比例铺到时间轴」对齐，再按标点切成 8–24 字的字幕行。
   不要把整段文字按字数摊到时长上——字幕会明显跟不上台词。
4. **有旁白时 BGM 压到 0.05–0.08**，并只用无人声纯音乐曲库。
5. **性能**：F1 的上下区是 `gblur` 做的（sigma ≈ 3% H），在全画布上非常慢。
   批量时可先降到 1/4 尺寸模糊再放大，视觉几乎一致而耗时降到 1/10 以内。
   编码用 `preset veryfast`，几何与观感不受影响。
6. **渲染并发要克制**：每支限 4 线程、整体并发 2–3，避免把机器压满
   （ffmpeg 编码是 CPU 密集，多路并发会互相抢核）。

## 当前状态

本 Mode 为**文档 + 脚本的最小可行版本，尚未完成真实作品验证**：

- 布局参数来自 3 个参考视频的实测（2026-12-05），参考截图与实测标注图已存入 `assets/pic/`。
- 决策脚本与渲染脚本已通过四个布局的端到端合成测试：几何与参考实测偏差 ≤1px，四个布局均已出片并抽帧检查。
- 但**还没有用真实主体素材产出过经用户确认的成片**。完成一支真实作品并由用户确认后，才能在主 `SKILL.md` 标记为已验证。
