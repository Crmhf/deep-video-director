# Framed-Video（装框视频）

把一支**横屏或 4:3 的老剧集/访谈/解说**放进 **9:16 竖屏容器**：上方是标题与一段思考，
中间是主体视频，下方是标签与出处。

本 Mode 只做「包装」：不重剪主体内容、不生成旁白，主体自带的画面与原声原样保留。

## 三层结构

```
方案（scheme）  ← 一整类片子的成片规格：文案规则 + 字幕样式 + BGM + 台标 + 淡入淡出
  └ 版式（layout）← 字块放在哪、字号基准：F1 / F2 / F3 / F4
      └ 规格（spec / plan）← 这一支的内容：标题、黄字、标签、出处、字幕 cue
```

- **方案**在 [`schemes/`](schemes/README.md)：先查有没有现成方案，有就直接用它的脚本出片。
- **版式**在 [`layouts/`](layouts/README.md)：只有几何和文字块位置，没有方案时按它选。
- **完整流程**见 [workflow.md](workflow.md)。

## 现成方案

| 方案 | 名称 | 版式 | 一句话 | 状态 |
| --- | --- | --- | --- | --- |
| [H1](schemes/H1-国产历史剧.md) | 国产历史剧 | F1 | 上区白主题句 + 黄字思考（2-3 排固定常驻），下区「标签/出处」两行贴在主体视频下方，主体烧贴着语音走的大号白字幕（无标点），BGM 压到听不清台词，首尾各淡 1 秒 | 已出片（《东周列国·春秋篇》第 108 支验证） |
| [H2](schemes/H2-文字解说.md) | 文字解说 | F1 | 在 H1 的装框上加一层「我的解说」：主体播到要解释的地方插一段解说，黄字字幕压在主体原字幕的位置上把原字幕盖住；画面可定住（拍照：快门声+白闪）、换成照片、换成别的视频，或照常播（overlay，原声压到 16%） | 已出片（《鬼谷子》第 003 集一段验证） |

## 快速开始（H1 方案）

```bash
cd modes/framed-video

# 1) 字幕 cue：whisper 词级时间轴 + 云端 ASR 文字，按台词断行
python3 scripts/cues_wordlevel.py --plan <plan.json> --no 108 \
    --asr-dir <云端ASR的srt目录> --src-dir <主体视频目录> \
    --out /tmp/cues_108.json

# 2) 出片
python3 scripts/render_scheme.py --scheme schemes/H1-国产历史剧.json \
    --plan <plan.json> --no 108 --outdir <输出目录> --cues /tmp/cues_108.json
```

`<plan.json>` 每一支的字段见 [`templates/plan.H1-国产历史剧.json`](templates/plan.H1-国产历史剧.json)。

没有方案时走通用流程：`plan_framed_video.py` 选布局 → `render_framed_video.py` 渲染。

## 快速开始（H2 文字解说方案）

在 H1 的装框上加一层「我的解说」：主体播到需要解释的地方插一段解说，
解说配黄字字幕（压在主体原字幕的位置上，把原字幕盖住），
画面可以定住（拍照：快门声 + 白闪）、换成照片、换成别的视频，也可以照常播。

```bash
cd modes/framed-video

# 1) 生成解说配音（本地 qwen3-tts 音色克隆）
python3 scripts/tts_narration.py --plan <plan.H2.json> --outdir <解说目录>

# 2) 需要插照片时先生成
python3 scripts/gen_photo.py --prompt "…" --out <照片.png>

# 3) 出片
python3 scripts/render_scheme_narration.py --scheme schemes/H2-文字解说.json \
    --plan <plan.H2.json> --outdir <输出目录> --narration-dir <解说目录>
```

解说可以插在画面的任何位置——不一定要等画面停下来（`kind: "overlay"`）。

## 脚本

| 脚本 | 作用 |
| --- | --- |
| `scripts/render_scheme.py` | 按方案出片（复用版式与渲染器；下区多行、主体原声淡入淡出、字幕去标点都是方案级的） |
| `scripts/cues_wordlevel.py` | 重建「贴着语音走」的字幕 cue：whisper 词级时间戳 + 云端 ASR 文字，逗号处断行（换人说话不并成一行），裁掉片段外的话 |
| `scripts/render_framed_video.py` | 通用渲染器（版式 → 成片），也支持预览图 |
| `scripts/plan_framed_video.py` | 按文字字段推荐版式、推导三段几何、校验行数与上下区高度 |
| `scripts/_fv_common.py` | 版式公共库（几何、字体、换行、文字精灵） |
| `scripts/scan_assets.py` | 扫描本 Mode 的资产并更新总账 |
| `scripts/render_scheme_narration.py` | **方案二 H2 的渲染器**：主体分段 + 解说块拼接（定住/照片/别的视频/叠在画面上）+ 黄字解说字幕 + 快门声，再套方案一的上下区 |
| `scripts/tts_narration.py` | 生成「我的解说」配音（本地 qwen3-tts 音色克隆，默认音色 `voices/地缘-深沉.wav`） |
| `scripts/gen_photo.py` | 生成解说要插进去的照片（MiniMax 文生图） |
| `scripts/make_shutter_sfx.py` | 合成「拍照」快门音效（`assets/sfx/相机快门.wav`） |
| `scripts/find_pauses.py` | 找出主体剧情的停顿点（句尾附近的安静点），用来决定解说插在哪一秒 |

## 目录

```
modes/framed-video/
├── README.md              ← 本文件（Mode 入口）
├── workflow.md             ← 完整制作流程、采集项、规格字段、批量生产
├── band-style-guide.md    ← 上下区底图与文字样式规范
├── layouts/               ← 版式库：F1–F4 + 几何公式 + 决策规则
├── schemes/               ← 方案库：H1 国产历史剧（一整类片子的成片规格）
├── schemes/               ← 方案库：H1 国产历史剧 / H2 文字解说（一整类片子的成片规格）
├── styles/                ← 上下区底 style：实心蓝 / 主体模糊拉伸 / 深蓝渐变
├── templates/             ← spec / plan 示例
├── scripts/               ← 渲染与规划脚本
└── assets/                ← 参考截图、字体、资产总账
└── assets/                ← 参考截图、字体、资产总账、sfx（相机快门）
```

## 硬性规则（所有方案都要守）

- 主体区永远满宽；主体比例 16:9 / 4:3 / 3:2 / 1:1 / auto（auto 夹在 1.0–1.78）。
- 字号不得低于画布高度 1.8%（`allow_small` 的来源/署名除外）；超限改稿或换主体比例，**不压缩字号**。
- 一支作品最多两种字体、只用一种黄色（本库统一 `#F8D800`）。
- 上下区文字堆叠超出该区高度时直接报错，不静默缩小。
- 主体视频自带的字幕、角标、人名条原样保留；本 Mode 不改主体内容，只做包装。
- 主体自带台标/水印用 `subject.delogo` 抹掉（按**源片原始坐标**），不要裁画面。

## 踩过的坑（详见各方案文档）

- **whisper.cpp 开 `--vad` 时 token 级时间戳是压缩时间**，会越走越偏（实测 12–16 秒）；
  段级时间戳才对。要在方案脚本里做段内比例还原。
- **不要用「旧计划片段」的 cue 池吸附字幕行首**，窗口比旧片段早时整条字幕会被推到几十秒之后。
- **台词字幕要在逗号处断行**：ASR 稿的逗号标出「换人说话」的位置，不断会把两个人的话并成一行。
- **片段外的话不能上字幕**：剪辑点切在一句话中间时，片头那半句是上一段说的。
- **淡入淡出要文字层跟着画面一起**：文字层自己早半拍淡入，标题会在一片黑里先亮起来。
- 挑 BGM 先确认**无人声**（用 whisper-cli 跑一遍，全曲不出 srt 才是纯器乐）；音量压到台词以下 12dB 以上。
