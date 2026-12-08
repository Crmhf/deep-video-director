# Character-Animation（角色动画）

## 核心目标

做一支**本地确定性渲染**的二维角色动画：用**绑定数据**（部件 / 枢轴 / 层级 / 角度约束）+ **姿态库** + **动作时间轴**，逐帧算出每个部件的变换，渲染成帧序列再合成 MP4。

角色是**数据**，不是代码。换了角色只换数据包，渲染器一行不改。

本 Mode **不需要 AI 视频模型**：角色动作来自绑定与插值，不是 AI 生成的运动。背景与道具可以用 `MiniMax-H3-Image` 生成，但那是静态素材，不是动作。

移植自开源项目 [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) 的 `character-animation` pipeline（`pipeline_defs/character-animation.yaml`、`skills/pipelines/character-animation/`、`.agents/skills/character-rigging/`、`.agents/skills/svg-character-animation/`、`.agents/skills/pose-library-design/`、`.agents/skills/character-animation-qa/`、`tools/character/character_animation.py`），按本 skill 的模型栈、字体与本地渲染器改写。

## 与其它 Mode 的边界

| 内容 | 归属 |
| --- | --- |
| 可复用卡通角色 + 姿态表演 + 本地确定性渲染 | **本 Mode** |
| 第一人称讲述 + 人物重现 | Storytime Animation |
| 旁白驱动、逐句配画面 | Animated Explainer |
| 真人出镜口播 | Talking-Head |

用户说「卡通角色动画」「吉祥物动画」「人物能动起来」「角色演示动画」时路由到本 Mode。

**不要**把本 Mode 当成「用 AI 生成一段角色视频」的路子 —— 本 Mode 的动作全部由绑定数据插值得到。

## 必须读取

开始前完整读取：

- [绑定规范](rig-guide.md)（部件 / 枢轴 / 层级 / 姿态 / 动作时间轴的数据格式）
- 主 skill 的 [关键帧生成指南](../../references/keyframe-generation-guide.md)（背景与道具图）
- 主 skill 的 [执行 API 参考](../../tools/douzimi-api.md)
- 主 skill 的 [背景音乐指南](../../references/background-music-guide.md)

## 采集项

| 项 | 说明 |
| --- | --- |
| 题材与故事 | 一句话主线；本 Mode 的最小单位是**一个表演节拍** |
| 角色数 | **1–2 个**是甜区；角色越多，绑定与姿态的工作量成倍涨 |
| 角色设定 | 体型、外形、性格；是否有配饰（围巾、眼镜、书包） |
| 需要的情绪 | 剧本真正用到的情绪，不要凭想象堆 |
| 需要的动作 | 走、挥手、点头、眨眼、伸手…… |
| 视图数 | **正面 + 侧面**是 MVP；每多一个视图，资产与姿态都翻倍 |
| 画幅与时长 | 9:16 或 16:9；时长决定要多少个节拍 |
| 音频架构 | 纯音乐 / 旁白 / 角色对白 / 旁白 + 角色音效 —— 四选一，先锁死 |
| 音乐 | 从 `bgm/` 曲库取；没有则纯静音 |

## 完整制作流程

产物目录：`<videoRoot>/<YYYYMMDD>/<作品名>/`。下面用 `W=<作品名>` 指代。

### 1. 调研参考与可行性

有参考片时，先判断它**到底用了什么技术**：

- 绑定驱动的本地动画；
- 逐帧手绘的传统动画；
- 视频生成；
- 静图运动（Ken Burns 之类）；
- 混合。

再找 3–5 个可参考的例子或技巧，把**本地能复现的**和**需要手绘/需要视频生成/需要更大素材库的**分开。

调研要记下的字段：

| 字段 | 说明 |
| --- | --- |
| `character_animation_fit` | high / medium / low —— 本 Mode 能不能接得住这个参考 |
| `reference_motion_type` | 参考片用的技术 |
| `required_character_actions` | 本 Mode 需要能做的动作清单 |
| `rig_complexity` | 绑定复杂度估计 |
| `manual_asset_risks` | 哪些素材要手工画，本地做不到 |

**可复用的动画基元**（决定姿态库要备哪些）：走路循环、眨眼、转头、伸手、拍翅、squash/stretch、镜头平移/视差、粒子/天气。

**诚实要求**：参考是手绘逐帧时要说清楚。**不能让人以为自动绑定能出传统动画的手绘质感。**

### 2. 提案（要素齐全，等用户点头）

每个方案必须给出：

- 角色与职责；
- 视觉风格；
- 动作复杂度；
- 绑定复用策略；
- 样片计划；
- 音频架构；
- 音乐方案；
- **渲染方案**（本 Mode 只有一条路：本地 pycairo 逐帧渲染；若想换路线必须先说明）；
- 成本估计；
- **诚实的局限说明**。

**样片先行**：批量生成资产之前，先做一支 **10–15 秒样片**，里面必须有：

- 一个主角；
- 一次表情变化；
- 一个身体动作；
- 一种镜头/背景处理；
- 一个音频/音乐点。

**样片没被认可，不许批量做资产。** 这是本 Mode 成本最高的一个坑。

**成本诚实**：本地渲染**渲染便宜、编排贵**。分开报：素材生成成本、TTS/音乐成本、本地渲染成本、人工复杂度风险。

### 3. 剧本（写成能演的节拍）

**先锁音频架构**（四选一）：纯音乐 / 旁白 / 角色对白 / 旁白 + 角色音效对白。

再把故事拆成**能用姿态演出来的节拍**。每个节拍写清**视觉上变了什么**：

| 维度 | 例 |
| --- | --- |
| 情绪 | 从平静到惊讶 |
| 视线 | 看向左侧、抬眼看 |
| 身体姿态 | 挺直、后仰、伸手 |
| 道具互动 | 拿起、放下、指向 |
| 镜头 | 中景、推近、轻微平移 |
| 环境 | 白天转黄昏 |

**写作规则**：

- 短节拍 + **可读的停顿**（hold 是表演的一部分）；
- 除非用户明确批准，不要写需要大量独特手绘姿态的动作；
- **对白要短到能用口型近似**（口型只能近似，不能对上每个音素）；
- 纯音乐/无声的段落要**加强身体表演说明**，否则画面会空。

### 4. 角色设计

每个角色定：`id`、职责、体型、风格。

再定三件事，**都要取最小值**：

1. 剧本真正需要的**情绪**范围；
2. 剧本真正需要的**动作**列表；
3. **视图**：正面 / 四分之三 / 侧面 / 背面；MVP 只做一到两个。

再记下**贴在角色身上的道具**：围巾、羽毛、书包、眼镜。

**约束**：

- 一到两个角色是甜区；
- 动物角色需要物种专属的部件与动作循环；
- **多视图会让资产和姿态成倍涨**；
- **不要发明超出时长的多余姿态**。

质量线：**角色设计到位，意思是不看任何参考图，别人也能推断出必须存在哪些部件、表情和动作。**

### 5. 绑定规格与姿态库

见[绑定规范](rig-guide.md)。核心产物三份 JSON：

| 文件 | 内容 |
| --- | --- |
| `rig_plan.json` | 每个角色的部件、枢轴、层级、角度约束、视图、所需姿态 |
| `pose_library.json` | 每个角色的姿态表、口型表、动作循环 |
| `action_timeline.json` | 每个场景的定时动作 |

脚本：

```bash
python3 modes/character-animation/scripts/build_rig.py \
  --design "$W/temp/docs/character_design.json" --out "$W/temp/docs/rig_plan.json"

python3 modes/character-animation/scripts/build_pose_library.py \
  --rig "$W/temp/docs/rig_plan.json" --out "$W/temp/docs/pose_library.json"

python3 modes/character-animation/scripts/build_action_timeline.py \
  --scenes "$W/temp/docs/scene_plan.json" --fps 30 \
  --out "$W/temp/docs/action_timeline.json"
```

**质量线**：

- 每个会动的部件都有枢轴；
- 每个需要的动作都有对应姿态或程序化策略；
- **每个姿态都写明改了哪些部件**（其余部件保持默认）；
- 已知的高风险动作**写出来，不藏着**。

**角色差异是数据**。渲染器不该为「老鼠」和「鸟」写两套代码 —— 鸟多一个 `wing_left`，老鼠多一个 `tail`，两者喂给同一套插值与时间轴编译器。

### 6. 场景规划

每个场景写清：**角色 ID、情绪节拍、动作序列、镜头/取景、背景、道具、特效、所需资产、转场说明**。

**复杂度预算**：宁可少而强，不要多而碎：

```
一个交代镜头 → 一个动作节拍 → 一个反应节拍 → 一个收束节拍
```

除非用户批准了那个复杂度，否则不要规划需要大量独特视图或复杂物理接触的场景。

### 7. 素材

**只做 `rig_plan` 真正需要的部件。** 每个可动部件**单独一个文件**，**保持透明背景**，并记录 prompt、模型名与来源。

角色部件放：

```
$W/temp/assets/characters/<character-id>/parts/
$W/temp/assets/characters/<character-id>/poses/
$W/temp/assets/characters/<character-id>/previews/
```

背景放 `$W/temp/assets/backgrounds/`。

生成背景/道具图用 `MiniMax-H3-Image`（见[执行 API 参考](../../tools/douzimi-api.md)）：`size` 是唯一精确的画幅控制方式，prompt 里不得出现比例词。

**质量线**：`rig_plan` 引用的每个部件在合成前必须存在。**缺件是阻塞项**，除非动作时间轴里把用到它的动作删掉。

### 8. 动作时间轴（表演的编排）

把场景节拍翻译成**定时动作**。

**表演四拍**：

```
anticipation → action → hold/reaction → settle
```

主角是 `anticipate → perform → settle`，配角是 `react → follow → settle`。

**不要把所有东西都做成连续动画。停顿本身就是表演。**

时间分配（脚本的默认值，可按节拍改）：

| # | 起点 | 时长 | 动作 | 姿态 | 缓动 |
| --- | --- | --- | --- | --- | --- |
| 1 | 场景起点 + 偏移 | min(0.5, 时长/4) | anticipate / react | idle | power2.out |
| 2 | 起点 + 25% 时长 + 偏移 | 35% 时长 | perform / follow | 主节拍用主姿态，否则 surprised | back.out |
| 3 | 起点 + 70% 时长 + 偏移 | 25% 时长 | settle | idle | power2.inOut |

**偏移**：第 n 个角色（从 0 开始）延迟 `min(时长 × 0.08 × n, 时长 × 0.2)` —— 角色不同步，但也不会拖出场景。

口型与手势节拍要**对齐对白或音乐**。动作密度要读得懂。

### 9. 渲染与合成

**本 Mode 的渲染器是本地 pycairo 逐帧渲染**（不依赖浏览器、不依赖 GSAP）：

```bash
python3 modes/character-animation/scripts/render_rig.py \
  --rig "$W/temp/docs/rig_plan.json" \
  --poses "$W/temp/docs/pose_library.json" \
  --timeline "$W/temp/docs/action_timeline.json" \
  --background "$W/temp/assets/backgrounds/bg_01.png" \
  --out "$W/temp/videos/frames" --fps 30 --width 1080 --height 1920
# 帧序列 → MP4
ffmpeg -y -framerate 30 -i "$W/temp/videos/frames/%05d.png" \
  -c:v libx264 -pix_fmt yuv420p -r 30 "$W/temp/videos/角色动画.mp4"
```

渲染规则（来自源项目的 SVG 动画规则，改写为本地渲染口径）：

- 只动 **transform**（x / y / scale / rotation），不动布局；
- 部件在枢轴处**始终连着**，不脱节；
- 眨眼、视线、口型要**分开到能读出来**；
- 姿态的**停顿要够长**，长到情绪能传出去；
- 帧采样要能看到**有意义的差异**，不是冻住的动画。

### 10. 质检（六层）

1. **数据校验**：绑定、姿态、时间轴三份 JSON 字段齐全、互相引用得通。
2. **静态资源检查**：`rig_plan` 引用的每个部件与背景都真实存在。
3. **动作检查**：每个场景都有定时动作，每个动作都映射到姿态或程序化效果。
4. **帧差检查**：抽帧对比，帧与帧之间**有**位移（不是冻帧）。
5. **成片检查**：ffprobe 时长/分辨率/音频，抽帧看。
6. **人眼检查**：看有没有**部件脱节、层级错、角色出画、表情读不出来、文字糊**。

判定：

| 结论 | 条件 |
| --- | --- |
| pass | 技术检查都过，表演读得出来 |
| revise | 绑定或时间轴有问题但能修 |
| fail | 缺素材、渲染空白、运行失败 |

**revise 或 fail 时不得把成片当成完成品交给用户。**

### 11. 交付

- 成片 MP4；
- 封面/海报帧：**主角情绪能读出来**的那一帧；
- 标题与简介；
- **如实说明**视觉处理方式（本地绑定渲染 / 混合）；
- 如果只是样片，**明确标注是样片**；
- 如果受了参考启发，描述启发但**不声称是复制**。

## 质量门槛与失败条件

以下任一成立即**不算完成**：

- 样片未经用户认可就批量做了资产。
- 角色差异写进了代码而不是数据。
- 某个会动的部件没有枢轴。
- 某个动作没有对应姿态或程序化策略。
- 有动作在时间轴里可渲染，但绑定做不到（**要报阻塞项，不要偷偷改成静图运动**）。
- 帧采样显示画面是冻的。
- 把样片当作成品交付。

## 目录结构

```
<videoRoot>/<YYYYMMDD>/<作品名>/
├── temp/
│   ├── assets/
│   │   ├── characters/<character-id>/{parts,poses,previews}/
│   │   └── backgrounds/
│   ├── docs/           # character_design.json / rig_plan.json
│   │                   # pose_library.json / scene_plan.json / action_timeline.json
│   ├── videos/         # frames/ 帧序列 + 中间片
│   ├── audio/          # 旁白与音乐
│   └── images/         # 背景与道具原图
└── <作品名>-成片-vN.mp4
```

## 当前状态

**文档 + 脚本的最小可行版本，尚未完成真实作品验证。** 绑定数据格式、姿态库结构、动作时间轴编译规则与六层质检口径移植自 OpenMontage 已验证的源仓库；渲染器改写为本机 pycairo 逐帧渲染（源项目用浏览器 + GSAP，本机无浏览器环境），**因此渲染观感与源项目不同**。尚未用真实角色素材产出过经用户确认的成片，用于真实作品并经用户确认前，不得对外宣称已验证。
