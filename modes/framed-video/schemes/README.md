# 装框视频方案库（schemes）

**方案（scheme）= 版式（layout）+ 文案规则 + 字幕样式 + BGM + 画面处理。**

`layouts/` 管的是「字放在哪、字号多大」——几何与文字块位置；
`schemes/` 管的是「一整类片子成片长什么样」——标题怎么写、字幕多大、背景音乐多轻、
台标怎么擦、整条流水线怎么跑。

三层关系：

```
方案（scheme）   ← 一类片子的完整规格：H1 国产历史剧 / H2 文字解说
  └ 版式（layout）← 字块的位置与字号基准：F1 / F2 / F3 / F4
      └ 规格（spec）← 这一支的具体内容：标题、黄字、详解、出处、字幕 cue
```

一个方案可以复用任意版式；`schemes/<id>.json` 里用 `layout` 指定它默认用哪个。

## 方案清单

| 方案 | 名称 | 版式 | 一句话 | 状态 |
| --- | --- | --- | --- | --- |
| [H1](H1-国产历史剧.md) | 国产历史剧 | F1 | 上区白主题句 + 黄字思考（2-3 排固定常驻），下区「标签/详解/出处」三段，主体烧贴着语音走的大号白字幕，BGM 压到 -43dB | 已出片（108 支验证） |
| [H2](H2-文字解说.md) | 文字解说 | F1 | 在 H1 的装框上加一层「我的解说」：主体播到要解释的地方插一段解说，黄字字幕压在主体原字幕的位置上把原字幕盖住；画面可定住（拍照）、换成照片、换成别的视频，或照常播（overlay） | 已出片（《鬼谷子》第 003 集两段验证） |
| [H4](H4-年代怀旧剧.md) | 年代怀旧剧 | F1 | 4:3 年代/怀旧题材老剧集装框成竖屏：上区白主题句 + 黄字思考（2-3 排固定常驻），下区「标签/出处」两行，主体烧大号白字幕；感悟只谈生活情感不谈政治；BGM 按剧情情绪从中国风纯音乐里选 | 已出片（《年轮》150 支验证） |

## 怎么选方案

1. 用户点名要哪种片子风格（历史剧 / 讲史 / 访谈）→ 直接选对应方案。
2. 只给了版式需求（上下文字 + 中间视频）→ 走 `layouts/README.md` 的决策规则选 layout，
   没有对应方案时用 `render_framed_video.py` 走裸版式。
3. 方案不对就**新建一个方案**，别去改已有方案的定义——方案是「一整类片子的规格」，
   改一个等于把所有用它出过的片子都改了。

## 方案里放什么

| 字段 | 说明 |
| --- | --- |
| `layout` | 默认版式 id |
| `canvas` | 画布比例/尺寸/帧率 |
| `subject` | 主体比例、裁切方式、台标擦除（`delogo`） |
| `band` | 上下区底（`blur` / `solid` / `gradient`） |
| `text` | **文案规则**：标题多长、黄字几排怎么写、下区三段怎么排（`bottom_order`） |
| `subtitles` | 字幕样式：字体、字号、单行字数上限、libass 样式串、生成 cue 的脚本 |
| `bgm` | 背景音乐目录、音量、选曲规则（只要纯器乐、够长） |
| `fade` / `text_fade` | 画面首尾淡入淡出、文字层淡入 |
| `enc` | 编码参数：`crf` / `preset`。批量出片用 `{"crf": 26, "preset": "veryfast"}` 压体积（方案不写才用渲染器原来的 crf 20 + veryfast） |
| `pipeline` | 这一类片子的出片步骤（给人看的） |

## 出片

```bash
cd modes/framed-video

# 1) 字幕 cue（贴着语音走）
python3 scripts/cues_wordlevel.py --plan <plan.json> --no 108 \
    --asr-dir <云端ASR的srt目录> --src-dir <主体视频目录> --out /tmp/cues_108.json

# 2) 出片
python3 scripts/render_scheme.py --scheme schemes/H1-国产历史剧.json \
    --plan <plan.json> --no 108 --outdir <输出目录> --cues /tmp/cues_108.json
```

`--plan` 里每一支的字段：`no` / `source`（主体视频路径）/ `start` / `duration` /
`title` / `subtitle`（黄字，`\n` 分行）/ `tags` / `detail`（详解段落）/
`source_line`（出处行）。下区三段的先后由方案的 `text.bottom_order` 决定。

也可以直接用通用渲染器：`python3 scripts/render_framed_video.py <spec.json>`。
