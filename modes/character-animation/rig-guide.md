# Character-Animation 绑定规范

本规范定义**绑定数据、姿态库、动作时间轴**三份 JSON 的格式，以及本地渲染器怎么读它们。移植自 OpenMontage 的 `.agents/skills/character-rigging/`、`.agents/skills/pose-library-design/`、`.agents/skills/svg-character-animation/` 与 `tools/character/character_animation.py`。

## 五条铁律

1. **角色是数据包，不是代码。** 渲染器对任何角色一视同仁。
2. **枢轴与画作同一坐标系。** 枢轴坐标就是部件图上的像素坐标，不做换算。
3. **约束存在关节的角度区间里**，防止肢体转到不可能的位置。
4. **层级显式声明**，不靠 SVG 源码顺序（图是生成的，顺序不可靠）。
5. **先做一个视图**，镜头表需要了才加。

## 部件与枢轴

**八类部件**：躯干、头、眼/瞳孔、眉、口型、四肢/翅膀、尾/配饰、道具。

**每个会动的部件都要有枢轴。** 有父子关系时，父部件要声明 `parent`。

**质量清单**：

- 每个会动的部件都有枢轴；
- 需要层级关系的子件都有父件；
- **口型是独立资产或独立路径组**（否则读不出说话）；
- **视线要变时，眼与瞳孔要分开**；
- **角色会拿的东西，道具要独立**。

## rig_plan.json

```json
{
  "version": "1.0",
  "characters": [
    {
      "character_id": "mouse",
      "rig_type": "svg_rig",
      "parts": [
        { "id": "body", "kind": "torso", "layer": 20 },
        { "id": "head", "kind": "head", "layer": 40, "parent": "body" },
        { "id": "arm_right", "kind": "limb", "layer": 35, "parent": "body" }
      ],
      "joints": {
        "head": { "pivot": [320, 180], "rotation": [-20, 20], "scale": [0.8, 1.2] },
        "arm_right": { "pivot": [390, 310], "rotation": [-70, 95], "scale": [0.8, 1.2] }
      },
      "layers": ["arm_right", "body", "head"],
      "views": ["front", "side"],
      "required_poses": ["idle", "blink", "look_left", "look_right", "surprised"],
      "required_actions": ["wave"],
      "risks": ["Generated pivots are first-pass estimates; review with preview frames."]
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `parts[].id` | 部件标识，姿态表按这个名引用 |
| `parts[].kind` | 部件类型：`torso` / `head` / `eye` / `pupil` / `brow` / `mouth` / `limb` / `wing` / `tail` / `prop` |
| `parts[].layer` | 层级，**数字越大越靠前** |
| `parts[].parent` | 父部件 |
| `joints.<part>.pivot` | 枢轴 `[x, y]`，与部件图同坐标系 |
| `joints.<part>.rotation` | 允许的旋转区间 `[最小角, 最大角]`，**这就是约束** |
| `joints.<part>.scale` | 允许的缩放区间 |
| `layers` | 按 layer 升序排的部件 id 数组，**渲染器照它画** |
| `required_poses` | 必须存在的姿态名 |
| `required_actions` | 必须能做的动作名 |
| `risks` | 已知风险，写出来不藏着 |

**没有独立的 `constraints` 字段** —— 约束就表达成 `joints.<part>.rotation` 的角度区间。

### 默认绑定几何（脚本的起始值）

`build_rig.py` 用这一套作为起点（这是源项目验证过的一套坐标）：

| 部件 | 类型 | layer | 父件 | 枢轴 |
| --- | --- | --- | --- | --- |
| body | torso | 20 | — | [320, 380] |
| head | head | 40 | body | [320, 220] |
| eye_left | eye | 50 | head | [288, 210] |
| eye_right | eye | 50 | head | [352, 210] |
| pupil_left | pupil | 51 | eye_left | [288, 210] |
| pupil_right | pupil | 51 | eye_right | [352, 210] |
| mouth | mouth | 52 | head | [320, 260] |
| arm_left | limb | 35 | body | [260, 330] |
| arm_right | limb | 35 | body | [380, 330] |
| leg_left | limb | 10 | body | [285, 470] |
| leg_right | limb | 10 | body | [355, 470] |

按角色条件追加（**用数据判断，不是写分支代码**）：

| 条件 | 追加部件 |
| --- | --- |
| `body_type` 含 tail，或 id 含 mouse | `tail`（layer 5，枢轴 [245, 425]） |
| 动作里含 wing，或 id 含 bird | `wing_left` / `wing_right`（layer 30，枢轴 [275, 330] / [365, 330]） |

角度区间：头与尾 `[-35, 35]`，其余 `[-75, 95]`；缩放统一 `[0.8, 1.2]`。

**这只是一份初稿估计值**，`risks` 里明写了这一点 —— 渲染出预览帧后必须回来改枢轴。

## pose_library.json

```json
{
  "version": "1.0",
  "characters": [
    {
      "character_id": "mouse",
      "poses": {
        "idle":   { "description": "Neutral readable hold", "parts": {}, "hold_frames": 24 },
        "blink":  { "description": "Quick eye close/open",
                    "parts": { "eye_left": { "scaleY": 0.08 }, "eye_right": { "scaleY": 0.08 } },
                    "hold_frames": 3, "transition": "power1.inOut" },
        "look_left":  { "parts": { "pupil_left": { "x": -6 }, "pupil_right": { "x": -6 } }, "hold_frames": 18 },
        "look_right": { "parts": { "pupil_left": { "x": 6 }, "pupil_right": { "x": 6 } }, "hold_frames": 18 },
        "surprised":  { "parts": { "head": { "y": -4, "rotation": -4 }, "mouth": { "shape": "small_o" } },
                        "expression": "surprised", "hold_frames": 24, "transition": "back.out" }
      },
      "mouth_shapes": {
        "closed":  { "description": "Neutral closed mouth" },
        "small_o": { "description": "Small open mouth for surprise or vowel" },
        "wide":    { "description": "Wide open mouth" },
        "smile":   { "description": "Smile shape" }
      },
      "action_cycles": {
        "walk":   ["walk_contact", "walk_passing"],
        "breathe": ["idle"]
      }
    }
  ]
}
```

### 姿态分类

| 类别 | 姿态 |
| --- | --- |
| 中性 | idle、breathe、listening |
| 注意 | look_up、look_down、look_left、look_right |
| 情绪 | happy、sad、surprised、worried、determined |
| 动作 | reach、point、hold、jump、flap、walk_contact、walk_passing |
| 口型 | closed、small_o、wide_open、smile、frown、phoneme 类 |

### 姿态的写法

姿态**只写改动的部件**，其余部件保持绑定默认值。部件的变换键：

| 键 | 含义 |
| --- | --- |
| `x` / `y` | 平移（像素） |
| `rotation` | 旋转（度，绕该部件的枢轴） |
| `scale` / `scaleX` / `scaleY` | 缩放 |
| `shape` | 口型名，指向 `mouth_shapes` |

`hold_frames` 是这个姿态**停住**多少帧；`transition` 是进入这个姿态的缓动。

**缓动名**（渲染器支持的一组）：

| 缓动 | 效果 |
| --- | --- |
| `linear` | 匀速 |
| `power1.inOut` / `power2.inOut` | 轻微加减速（默认） |
| `power2.out` | 快出慢停（预备拍用） |
| `back.out` | 回弹一下（惊讶等夸张表情） |
| `sine.inOut` | 平滑摆动（呼吸） |

### 动作循环

**只在复用两次以上、或对故事核心时才定义循环。** 循环至少要有**接触相位**与**过渡相位**（`walk_contact` / `walk_passing`），否则走起来像滑冰。

## action_timeline.json

```json
{
  "version": "1.0",
  "fps": 30,
  "scenes": [
    {
      "scene_id": "scene-1",
      "start_seconds": 0,
      "end_seconds": 4,
      "camera": { "framing": "medium" },
      "background": "背景描述或背景图文件名",
      "effects": [],
      "actions": [
        { "at_seconds": 0.0,  "duration_seconds": 0.5, "character_id": "mouse",
          "action": "anticipate", "pose": "idle", "easing": "power2.out" },
        { "at_seconds": 1.0,  "duration_seconds": 1.4, "character_id": "mouse",
          "action": "perform", "pose": "surprised", "easing": "back.out",
          "notes": "看到发光的种子" },
        { "at_seconds": 2.8,  "duration_seconds": 1.0, "character_id": "mouse",
          "action": "settle", "pose": "idle", "easing": "power2.inOut" }
      ]
    }
  ]
}
```

| 字段 | 含义 |
| --- | --- |
| `at_seconds` | 动作起始时间（绝对秒） |
| `duration_seconds` | 动作时长 |
| `character_id` | 哪个角色 |
| `action` | `anticipate` / `perform` / `settle` / `react` / `follow` / 自定义 |
| `pose` | 目标姿态名（指向 `pose_library`） |
| `easing` | 缓动名 |
| `notes` | 表演备注 |

**每个场景都要有定时动作，每个动作都要映射到姿态、动作循环或程序化效果** —— 渲染器必须能执行它。

## 渲染器怎么读这三份数据

```
时间 t（秒）
  → 帧号 = round(t × fps)
  → 找到 t 落在哪个 scene
  → 找到该 scene 里 t 落在哪个 action
  → 计算该 action 的进度 p ∈ [0,1]（按 easing 曲线）
  → 从 action.pose 取目标姿态，从绑定默认值取起点姿态
  → 逐部件插值：x / y / scale / rotation
  → 按 joints.<part>.pivot 施加旋转，按 layers 顺序画
```

**只动 transform，不动布局。** 部件永远在自己的枢轴上旋转，所以运动中不会脱节。

**动作之间空隙怎么办**：没有 action 覆盖时，角色保持上一个姿态（hold）。**这正是「停顿也是表演」的机制** —— 别把时间轴填满。

**角度区间怎么用**：插值后的旋转值**要夹到** `joints.<part>.rotation` 区间内。超出区间的动作说明绑定不够，要么改区间，要么改动作，要么**报阻塞项**。

## 排错

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 部件转着转着脱节 | 枢轴坐标不对 | 枢轴必须落在部件图的连接点上 |
| 层级前后反了 | 靠了生成顺序 | 显式排 `layers`，渲染器只认它 |
| 画面是冻的 | 时间轴没有定时动作 | 每个场景都要有动作，且 `duration_seconds` > 0 |
| 动作读不出来 | 全程连续动画、没有停顿 | 加 hold，给 `hold_frames` 够长的帧数 |
| 肢体转到不可能的位置 | 缺角度约束 | 收紧 `joints.<part>.rotation` |
| 口型对不上词 | 口型只能近似 | 把对白写短，并接受近似 |
| 走路像滑冰 | 循环没有接触相位 | 补 `walk_contact` / `walk_passing` |
