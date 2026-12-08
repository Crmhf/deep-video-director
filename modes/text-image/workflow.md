# Text-Image（图文视频）

## 核心目标

把一段短文案做成一支**真实感风景视频 + 分层文字排版 + 背景音乐**的图文视频：背景是单镜头、缓慢运镜的写实风景（古建、雪山、云海、海浪、树影、航拍），文字以标题、正文、金句、署名等层级压在画面上并全程静止，风格克制、宏大、有呼吸感。

本 Mode 的产出是「可发布的图文短片」，不是解说动画、不是剧情影像，也不是古诗词丝帛视频。

## 与其它 Mode 的边界

| 内容 | 归属 |
| --- | --- |
| 写实风景 + 分层文字 + BGM，无旁白 | **本 Mode** |
| 旁白驱动、逐句配画面 | Animated Explainer |
| 第一人称讲述、人物重现 | Storytime Animation |
| 人物行动、对白、戏剧冲突 | Cinematic Drama |
| 古诗词 + 中国画静帧 + 竖排毛笔字幕 | Classical Poem |

用户说「图文视频」「图文」「文字视频」「语录视频」时优先使用本 Mode。

## 必须读取

开始前完整读取：

- [布局库](layouts/README.md)（含决策规则）与目标布局说明（`layouts/L1–L7`）
- [文字样式规范](text-style-guide.md)
- [背景风格](styles/realistic-landscape-cinematic.md)
- [资产总账](assets/ASSETS.md)（需要 BGM、字体或参考截图时）

需要 AI 生成背景时，再读取主 skill 的：

- [关键帧生成指南](../../references/keyframe-generation-guide.md)
- [分段视频生成指南](../../references/segment-video-generation-guide.md)
- [执行 API 参考](../../tools/douzimi-api.md)

## 三种输入形态

| 用户给的是 | 怎么做 |
| --- | --- |
| **成稿文案**（一段话 / 几行字） | 直接跑决策脚本拆层级、选布局、校验 |
| **半成稿要点**（几句零散的话） | 同上；缺失角色由脚本给补写建议，或由你补写后回灌校验 |
| **只有主题或需求**（「写一段关于坚持的话」） | 先跑 `--brief` 拿写作任务单，按约束写稿，再跑 `--text` 校验 |

任何形态都**不擅自改写用户原意**：拆层级、换布局可以，改措辞必须先问。

## 完整制作流程

1. **定文案与布局。** 按输入形态跑决策脚本：

   ```bash
   # 产物目录：<videoRoot>/<YYYYMMDD>/<作品名>/（videoRoot 见 config/paths.json）
   # 下面用 SPEC=<作品名>/temp/spec.json 表示

   # 成稿 / 半成稿
   python3 modes/text-image/scripts/plan_text_image.py \
     --text "用户文案" --bg mid --work 作品名 --spec "$SPEC"

   # 只有主题
   python3 modes/text-image/scripts/plan_text_image.py --brief "写一段关于坚持的话"
   ```

   脚本输出推荐布局、层级拆解、备选布局与改稿建议。**把拆解结果给用户确认**，尤其是脚本标注「需用户确认」的派生（把某句提为标题/金句、把对仗拆成上下两句）。

   `--bg` 取 `dark` / `mid` / `bright` / `contrast`，按实际背景亮度选；背景还没定就先用 `unknown`，定稿后重跑一次。

   用户指定布局时加 `--layout Lx`；有品牌角标加 `--brand` 或 `--brand-image`；有署名加 `--sign`。

2. **确认文案行数。** 脚本已按真实字体算过行数。超限时按改稿建议删字或换布局，**不压缩字号**。

3. **准备背景。** 用户提供素材直接用；AI 生成时先出写实关键帧并交用户确认，再做图生视频（参考主 skill 的关键帧与分段视频指南）。只有静帧时在规格里设 `"still_zoom": true`，渲染器会做缓慢推近。

4. **准备 BGM。** 从 [资产总账](assets/ASSETS.md) 选已有曲目，或让用户提供文件；也可以无 BGM（渲染器输出无音轨版本）。

5. **补全规格文件。** 决策脚本写出的 `<作品名>/temp/spec.json` 里背景与 BGM 是空的，补上 `background.path`、`bgm.path`、`duration` 与 `output`。`background.path` 与 `bgm.path` 可以写相对路径（按「作品 temp 目录 → 作品目录 → 当前工作目录」依次查找）或绝对路径。字段说明见 [templates/spec.example.json](templates/spec.example.json)。

6. **渲染。**

   ```bash
   # 先只渲染文字层做版面检查
   python3 modes/text-image/scripts/render_text_image.py "$SPEC" --dry-run
   # 确认无误后合成
   python3 modes/text-image/scripts/render_text_image.py "$SPEC"
   ```

   渲染器会校验字号下限、黄色数量、字体数量与行数上限，任一不满足直接报错退出，不静默压缩。

7. **质检。** 抽帧检查文字可读性、位置、层级与背景关系（见 [文字样式规范](text-style-guide.md) 的可读性检查）；检查时长、音量与首尾淡入淡出。文字位置按「墨迹包围盒」对齐，与参考视频实测值的偏差应在 0.5% 以内。

8. **交付。** 成片写入 `<作品名>/<作品名>-成片-vN.mp4`（版本号递增），过程文件留在 `<作品名>/temp/`。向用户返回本地路径，宿主支持媒体渲染时直接展示。

## 资产统一管理

背景音乐是技能级共享资产，放在技能根目录 `bgm/`（与 `voices/` 同级，各 Mode 均可取用）；**字体也是技能级共享**，放在技能根目录 `font/`（与 `bgm/` 同级）；参考截图是 text-image 专属，放在本 Mode 的 `assets/` 下。四个目录由脚本扫描生成清单：

| 目录 | 放什么 |
| --- | --- |
| `bgm/`（技能根目录） | 背景音乐音频（mp3 / m4a / wav） |
| `font/`（技能根目录） | 共享字体文件（ttf / otf / ttc），各 Mode 都能取用 |
| `assets/font/`（本 Mode 专属） | 只给 text-image 用的字体，放在这里会覆盖共享字体 |
| `assets/pic/` | 布局参考截图（png / jpg） |

新增或删除文件后运行：

```bash
python3 modes/text-image/scripts/scan_assets.py
```

脚本会重写 `assets/registry.json`（机器可读：路径、时长、尺寸、sha256、字体族名）和 `assets/ASSETS.md`（人工可读表格）；清单里的 `path` 一律相对技能根目录（deep-video-director/）。**选择 BGM、字体或参考图时只读这两份清单，不直接列目录。**

## 质量门槛与失败条件

以下任一存在时不得交付：

- 文案行数超过布局 `max_lines`，或字号被压缩到 1.8% 以下（`allow_small` 的版权/来源块除外）。
- 一支作品混用两种布局、两种黄色或三种以上字体。
- 文字压在人物面部、主体关键部位或画面最亮区域。
- 背景是插画、卡通、3D 渲染，或出现文字、水印、Logo。
- 背景有切镜、转场或快速运镜。
- 文字出现滚动、弹跳、逐字动画或字幕条。
- 实际输出尺寸与背景不一致，出现黑边、拉伸或文字被裁切。
- BGM 缺失却宣称有配乐，或文件无法解码。
- 决策脚本标注「需用户确认」的派生没有经过用户确认。

失败时保留规格文件、文字层 PNG、背景素材与 ffmpeg 报错，修正真实原因后重新渲染；不静默换布局、换背景或改文案。

## 目录结构

```
modes/text-image/
├── workflow.md                        # 本文件
├── text-style-guide.md                # 文字样式规范
├── layouts/                           # 布局库（README + L1–L7 + layouts.json）
├── styles/realistic-landscape-cinematic.md
├── assets/
│   ├── ASSETS.md                      # 资产总账（扫描生成）
│   ├── registry.json                  # 机器可读清单（扫描生成）
│   ├── font/                          # 字体
│   └── pic/                           # 布局参考截图
├── scripts/
│   ├── plan_text_image.py             # 决策层：按输入选布局、拆文字层级、校验
│   ├── render_text_image.py           # 渲染：文字层 + 背景 + BGM
│   ├── scan_assets.py                 # 扫描资产并重写清单
│   └── _ti_common.py                  # 共享工具（字体解析、中文换行、测量）
└── templates/spec.example.json        # 规格示例
```

技能根目录另有共享素材目录 `bgm/`（背景音乐，与 `voices/` 同级），清单见 `modes/text-image/assets/ASSETS.md`。

## 当前状态

本 Mode 为**文档 + 脚本的最小可行版本，尚未完成真实作品验证**：

- 布局参数来自 7 个参考视频的实测（含 2026-12-04 的字号/行距复测修正）。
- 决策脚本已通过 9 类典型输入的布局选择验证，渲染脚本已通过 7 个布局的端到端合成测试（文字位置与参考实测偏差 ≤ 0.25%）。
- 但**还没有用 AI 生成的真实背景产出过经用户确认的成片**。完成一支真实作品并由用户确认后，才能在主 `SKILL.md` 标记为已验证。
