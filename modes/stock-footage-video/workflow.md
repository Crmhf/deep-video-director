# Stock-Footage-Video（素材成片）

## 核心目标

把一段文案做成「现成视频素材 + 文字 + 音乐/配音」的短视频：背景来自素材库（免费素材站下载或 AI 生成的片段），文字按模板排版压在画面上，声音来自曲库 BGM 与 mimo 配音。整支片子由四个脚本在本地合成：取材 → 规划 → 配音 → 渲染。

本 Mode 的流程与两个关键环节（文案怎么整理成台词与画面关键词、素材视频怎么搜索下载并去重缓存）学习自开源项目 [MoneyPrinterTurbo](https://github.com/slmnb-lab/MoneyPrinterTurbo)，按本 skill 的目录约定与四个参考视频重写。

本 Mode 的产出是「可直接发布的素材成片」，不是关键帧动画、剧情影像或图文视频。

## 与其它 Mode 的边界

| 内容 | 归属 |
| --- | --- |
| 素材库/实拍视频 + 文字 + BGM/配音 | **本 Mode** |
| 单镜头写实风景 + 分层静止文字，无旁白 | Text-Image |
| 把用户给的横屏主体视频包进竖屏容器 | Framed-Video |
| 旁白驱动、逐句配 AI 动画画面 | Animated Explainer |
| 人物行动、对白、戏剧冲突 | Cinematic Drama |

用户说「素材视频」「混剪」「用现成视频配文字」「找点视频素材配上文案」「像这条一样一段一段出字」「多场景切换念台词」，或直接给出参考视频要求照着做时，使用本 Mode。只有一句风景 + 几行静止文字、且明确不要切镜时，才用 Text-Image。

## 必须读取

开始前完整读取：

- 本文与[文案整理指南](script-guide.md)（把文案整理成台词、搜索词与场景）
- 目标模板说明（`templates/T1–T4`）
- [文字样式规范](text-style-guide.md)
- 需要从素材站取材时读[素材获取指南](material-guide.md)；**其中写明了哪些站点需要 API Key 或 Cookie**，缺凭证时必须提醒用户，不得静默跳过或换成别的站

T3 / T4 要配音时再读主 skill 的 [mimo TTS 指南](../../references/mimo-tts-guide.md) 与[旁白生成指南](../../references/voiceover-guide.md)；需要 AI 生成背景片段时读[关键帧生成指南](../../references/keyframe-generation-guide.md)与[分段视频生成指南](../../references/segment-video-generation-guide.md)。

## 四种模板

| 模板 | 名称 | 画面 | 声音 | 默认比例 | 说明 |
| --- | --- | --- | --- | --- | --- |
| **T1** | 纯视频 + 固定文字 | 单镜头到底；金色标题 + 白色正文 + 文章出处（`@` 开头），全程静止 | 无配音；BGM 曲库 `经典纯音乐15秒` | 9:16 | [T1](templates/T1-static-text.md) |
| **T2** | 纯视频 + 文字不断出来 | 背景随素材切换；一组文字接一组出现（整组弹出、带 3 帧色散），底部两行页脚 | 无配音；BGM 曲库 `中国风纯音乐---386首` | 1:1 | [T2](templates/T2-sequential-text.md) |
| **T3** | 多背景切换 + 读台词 | 一句台词一个镜头；粗体白字字幕；右上角 Logo；片头封面占 3 帧 | 配音（默认克隆 `voices/地缘-深沉.wav`）+ 可选 BGM（中国风） | 9:16 | [T3](templates/T3-multi-scene-narration.md) |
| **T4** | 长背景切换 + 读台词 | 长镜头（至少 6 秒）叠化切换，切点只落在句首；灰色圆角底条字幕 | 配音（`地缘-深沉.wav`）+ 可选 BGM（中国风） | 9:16 | [T4](templates/T4-long-take-narration.md) |

模板参数（画布、字号、位置、节奏、曲库）集中在 [templates/templates.json](templates/templates.json)，数值来自四个参考视频的逐帧实测，参考截图在 `assets/pic/`。

用户给了参考视频但没说用哪个模板时，对照 `assets/pic/` 的四张参考帧判断，并把判断依据说给用户确认。

## 三种输入形态

| 用户给的是 | 怎么做 |
| --- | --- |
| **成稿文案** | 直接选模板规划；T3/T4 先按逗号级子句拆字幕，不改措辞 |
| **半成稿要点** | 先跑 `--brief` 拿写作任务单，按约束补写，再回灌校验 |
| **只有主题** | 先出写作任务单，写稿给用户确认后再继续 |

用户已经写好的文案**不擅自改写**：拆行、标关键词可以，改措辞必须先问。

## 完整制作流程

所有命令在技能根目录执行。产物目录是 `<videoRoot>/<YYYYMMDD>/<作品名>/`（`videoRoot` 见 `config/paths.json`），过程文件在其下的 `temp/`。隔天继续做同一个作品时加 `DVP_DATE=YYYYMMDD`，否则会落到当天的日期目录。

1. **定模板，拿写作任务单。**

   ```bash
   python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T3 --brief
   ```

   按[文案整理指南](script-guide.md)写稿或整理用户的稿子。

2. **取素材。** 用户给了视频文件就直接用；需要从素材站取时按[素材获取指南](material-guide.md)先写场景清单再下载：

   ```bash
   python3 modes/stock-footage-video/scripts/fetch_materials.py --scenes scenes.json --dry-run   # 先看候选
   python3 modes/stock-footage-video/scripts/fetch_materials.py --scenes scenes.json             # 下载到 mp4/down/<场景>/
   ```

   素材不够或质量不行时，可以用 AI 生成（关键帧 → 图生视频），把片段放进对应场景目录后运行 `fetch_materials.py --scan` 登记。

3. **规划。** 脚本会校验文案、拆行、排时间线、给每个镜头分配素材，写出 `temp/spec.json`：

   ```bash
   # T3 / T4：按 scenes.json 的场景顺序从素材库取片
   python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T3 --work 万象之窗 \
       --script-file 文案.txt --scenes scenes.json --logo logo.png --cover cover.jpg

   # T1 / T2：直接给素材文件或目录，顺序即镜头顺序
   python3 modes/stock-footage-video/scripts/plan_stock_video.py --template T2 --work 低谷 \
       --lines-file 台词.txt --ratio 1:1 --clips mp4/down/皮卡 --footer "致敬|每一个追梦的人"
   ```

   **把摘要给用户看**：拆行结果、镜头顺序、BGM 曲目，以及标「！」的提醒（自动标的关键词、素材循环、字体降级等）需要确认。

4. **配音（仅 T3 / T4）。** 逐句调 mimo 生成并记录真实时长，然后**重新规划一次**让时间线改用真实时长：

   ```bash
   python3 modes/stock-footage-video/scripts/tts_voiceover.py --work 万象之窗
   python3 modes/stock-footage-video/scripts/plan_stock_video.py ...（与第 3 步相同的参数）
   ```

   只重做某几句用 `--only 3,5 --force`。T1 / T2 没有配音，跳过这一步。

5. **渲染前预览。** 只排文字层、不编码，每句台词一张图，用来核对位置和换行：

   ```bash
   python3 modes/stock-footage-video/scripts/render_stock_video.py --work 万象之窗 --dry-run
   ```

6. **渲染。**

   ```bash
   python3 modes/stock-footage-video/scripts/render_stock_video.py --work 万象之窗
   ```

   先合成背景轨 `temp/bg.mp4`，再叠文字、混音、编码。渲染前脚本会校验字号下限、文字不出画、镜头首尾相接、素材与配音齐全，任一不满足直接报错，不静默压缩或补空帧。

7. **质检。** 渲染后看 `temp/preview/`：一张 12 格总览 + 每句台词中点各一张。

   - 文字位置、换行、颜色与模板说明里的参考实测一致（纵向偏差 ≤ 0.5%），没有出画、压边、被裁切。
   - 每句字幕出现时画面已经是这一句对应的镜头（多场景切换不串镜）。
   - 配音与字幕同步：可以听，或用 `ffmpeg -af silencedetect` 检出人声段落与 `spec.json` 的台词时间线比对。
   - 成片时长、画幅与 `spec.json` 一致，有音轨，首尾没有爆音或黑帧。

8. **交付。** 成片写入 `<作品名>/<作品名>-成片-vN.mp4`（版本号递增，不覆盖旧版本），过程文件留在 `temp/`。向用户返回本地路径，宿主支持媒体渲染时直接展示。

## 资产统一管理

| 目录 | 放什么 |
| --- | --- |
| `mp4/down/<场景名>/`（技能根目录） | 从素材站下载的视频与图片，按场景分目录；`mp4/down/index.json` 是素材索引（来源、时长、画幅、搜索词、sha256） |
| `bgm/`（技能根目录） | 背景音乐曲库，各 Mode 共享；本 Mode 默认用 `经典纯音乐15秒`（T1）与 `中国风纯音乐---386首`（T2–T4），可指定任何曲库、单曲或 `none` |
| `voices/`（技能根目录） | 参考音色；T3/T4 默认克隆 `voices/地缘-深沉.wav` |
| `font/`（技能根目录） | 共享字体；本 Mode 的粗黑体默认用 `font/DouyinSansBold-sans.ttf` |
| `ak/`（技能根目录，不进仓库） | 素材站的 API Key（`ak/key.md`）与 Cookie（`ak/pexels-cookie.txt`） |

重复取材不会重复下载：`fetch_materials.py` 按 URL 与文件内容去重，已在索引里的素材直接复用。新增素材后规划脚本用 `--scenes` 取片即可，不需要额外的清单步骤。

## 质量门槛与失败条件

以下任一存在时不得交付：

- 文案行数超过模板上限（T1 标题 3 行、正文 7 行、文章出处 2 行；T2 每组 2 行；T3/T4 每句 2 行字幕），或字号低于画布高的 1.8%。一律删字或拆行，**不压缩字号**。
- 一支作品用了超过 2 种字体角色，或 T1/T3/T4 的比例不是用户确认的比例。
- 文字超出画面或距左右边缘不到 2%（渲染器会报错/提醒）。
- 镜头没有首尾相接、总长与成片时长对不上、镜头素材或配音文件缺失。
- T3/T4 的配音没有全部生成就开始渲染，或某句的实际语速、音色明显与其余句子不一致。
- BGM 文件无法解码，或该有音轨的成片没有音轨。
- 从素材站取材时缺 API Key / Cookie 却没有提醒用户，或用了需要署名却未署名的素材。
- T1 的文章出处不是用户给出的真实来源（替文章编了一个署名）。
- 规划摘要里标「！」的自动决定（自动标的关键词、素材从头循环、字体降级）没有给用户确认。

失败时保留 `spec.json`、`timeline.json`、`temp/render.log` 与质检图，修正真实原因后重跑；不静默换模板、换素材或改文案。

## 目录结构

```
modes/stock-footage-video/
├── workflow.md                         # 本文件
├── script-guide.md                     # 文案整理：台词、关键词、搜索词、场景清单
├── material-guide.md                   # 素材获取：四个素材站、凭证、落点与筛选
├── text-style-guide.md                 # 文字样式规范（T1–T4 实测参数）
├── assets/
│   ├── ASSETS.md                       # 参考截图清单
│   └── pic/                            # 四个参考视频的截图
├── templates/
│   ├── templates.json                  # 画布、字体、T1–T4 全部参数
│   ├── T1-static-text.md … T4-long-take-narration.md
│   └── spec.example.json               # 规格示例
└── scripts/
    ├── fetch_materials.py              # 取材：搜索 → 筛选 → 下载到 mp4/down/<场景>/ → 写索引
    ├── material_sources.py             # 素材站适配（Coverr / Pexels / Pixabay / Unsplash）
    ├── plan_stock_video.py             # 规划：选模板、拆文案、排时间线、分镜头 → spec.json
    ├── tts_voiceover.py                # 配音：逐句 mimo 合成、整理静音与语速 → timeline.json
    ├── render_stock_video.py           # 渲染：背景轨 → 叠文字 → 混音 → 成片 + 质检图
    ├── _sf_common.py                   # 共享工具（模板、字体、换行、探测、密钥）
    ├── _sf_plan.py                     # 规划层纯函数
    ├── _sf_text.py                     # 文字层（描边、阴影、底条、按墨迹对齐）
    └── _sf_render.py                   # 渲染层（文字事件、逐帧状态、ffmpeg 滤镜图）
```

## 当前状态

本 Mode 已用真实素材把四个模板各跑通一支样片（文字位置与参考实测逐行比对，纵向偏差 ≤ 0.05%；T3/T4 的配音与字幕时间线逐句核对），**样片尚待用户确认**，确认前不得在主 `SKILL.md` 标记为已验证。

- 素材站里只有 Coverr 可以免凭证直接取材；Pexels / Pixabay / Unsplash 需要用户申请免费的 API Key（见[素材获取指南](material-guide.md)）。
- mimo 配音的语速每次生成都不同，脚本会在生成后裁掉首尾静音、压短句内过长停顿，并把明显慢于参考片的句子变速不变调提到接近参考语速（上限 1.5 倍）。
