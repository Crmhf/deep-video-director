# 素材获取指南

按场景搜索、筛选、下载背景素材，落到技能根目录的 `mp4/down/<场景>/`，并维护索引 `mp4/down/index.json`。搜索与下载的流程学习自 [MoneyPrinterTurbo](https://github.com/slmnb-lab/MoneyPrinterTurbo) 的 `app/services/material.py`：按搜索词逐个查、按时长过滤、挑合适的分辨率、按来源去重、下载后校验可解码、凑够数量就停；在此基础上加了按场景分目录、素材索引，以及免凭证的 Coverr。

## 先说凭证

**开始取材前先确认用户知道下面这张表**——除 Coverr 外，其余素材站都要先申请免费的 API Key。

| 来源 | 能取什么 | 需要什么 | 说明 |
| --- | --- | --- | --- |
| **Coverr** | 视频（1080p，可带封面图） | **不需要任何凭证** | 以横屏空镜、循环背景为主；竖屏约 2–3%；亚洲题材少 |
| **Pexels** | 视频（最高 4K） | 免费 API Key：`pexels.apiKey` | 支持按画幅筛选；网页端有 Cloudflare 人机校验 |
| **Pixabay** | 视频 | 免费 API Key：`pixabay.apiKey` | 自带标签，相关度稳定 |
| **Unsplash** | **只有照片** | 免费 API Key：`unsplash.accessKey` | 可做 T1 的静帧背景、片头封面、Logo 以外的图片素材 |
| AI 生成 | 视频 / 图 | 本地视频服务 | 关键帧 → 图生视频，见主 skill 的[关键帧生成指南](../../references/keyframe-generation-guide.md) |
| 用户直接提供 | 任意 | 无 | 文件、目录或素材直链 |

遇到以下情况**必须提醒用户**，不得静默跳过或改用别的站：

- 缺 Key：脚本报「没有可用的素材源，缺凭证」并列出每个站缺的字段与申请地址。提醒用户申请后把 Key 写进 `ak/key.md`；在此之前只能用 Coverr、AI 生成或用户自备素材。
- Pexels 网页端被拦（HTTP 403 / 返回 HTML）：说明 Cloudflare 校验没过。要么改用官方 API Key，要么让浏览器与脚本走同一个出口 IP（`--proxy`）并带上网页端 Cookie（存 `ak/pexels-cookie.txt`）与同一个 UA。
- 用户提供了站点 Cookie：它含有登录态，只保存在本机的 `ak/` 目录（已被 `.gitignore` 排除），**不要回显到对话、日志或任何会提交的文件里**。

## 申请 Key 并启用

1. 打开申请页，注册后即可拿到 Key（都免费）：

   | 站点 | 申请地址 | `ak/key.md` 里加一行 |
   | --- | --- | --- |
   | Pexels | <https://www.pexels.com/api/account/> | `- pexels.apiKey: <Key>` |
   | Pixabay | <https://pixabay.com/api/docs/> | `- pixabay.apiKey: <Key>` |
   | Unsplash | <https://unsplash.com/developers> | `- unsplash.accessKey: <Key>` |

2. Key 只写在本机私有的 `ak/key.md`（每行 `- 配置段.字段: 值`，与 `config/models.js` 的密钥读法一致），不写进模板、文档或任何会提交的文件，也不要在回复里显示它的值。
3. 重新运行取材命令。`--provider auto` 会按 Coverr → Pexels → Pixabay 的顺序使用已有凭证的站点；也可以用 `--provider pexels` 指定。

真实密钥与 Cookie 的唯一存放处是 `ak/`。脚本在缺凭证时的报错里只写字段名，不打印任何密钥值。

## 素材落到哪里

```
mp4/down/
├── index.json                       # 素材索引（版本、每条素材的来源与参数）
├── 城市夜景/
│   ├── coverr-09Y673QBFs-Man_putting_on_a_shirt.mp4
│   └── pexels-1234567-city-traffic.mp4
└── 云海山林/
    └── …
```

- 文件名：`<站点>-<素材ID>-<标题前 48 个字符>.mp4`（图片为 `.jpg`）。
- 同一条素材（同一站点、同一 ID）已在索引里时直接复用，不重复下载；下载后用 ffprobe 复核可解码，再写索引。
- 索引里每条记录：`provider`、`kind`（video / image）、`id`、`scenes`、`title`、`tags`、`duration`、`width`、`height`、`vertical`、`people`、`premium`、`ai_generated`、`source_url`、`page_url`、`terms`、`sha256`、`bytes`、`added`。
- `mp4/` 整个目录不进仓库。手工放进场景目录的素材用 `--scan` 补登记。

规划时用 `plan_stock_video.py --scenes scenes.json` 按场景名从这里取片。

## 命令

```bash
S=modes/stock-footage-video/scripts

# 1. 按场景批量取材（推荐）：每个场景给 2–3 个英文搜索词
python3 $S/fetch_materials.py --scenes scenes.json --dry-run     # 只列候选与排除原因，不下载
python3 $S/fetch_materials.py --scenes scenes.json               # 下载

# 2. 单个场景
python3 $S/fetch_materials.py --scene 雪山 --terms "snow mountain,alpine lake" --need 3

# 3. 浏览器里挑好了，按 Coverr ID 或直链直接下载
python3 $S/fetch_materials.py --scene 雪山 --urls "coverr:TV8wU3ruAA,https://cdn.coverr.co/videos/xxx/1080p.mp4"

# 4. 登记手工放进去的素材（含 AI 生成的片段）
python3 $S/fetch_materials.py --scan
```

`scenes.json` 的字段（只有 `scene` 与 `terms` 必填，其余不写就用命令行参数的值）：

| 字段 | 含义 |
| --- | --- |
| `scene` | 场景名，用作 `mp4/down/` 下的子目录名，可以用中文 |
| `terms` | 英文搜索词数组（见[文案整理指南](script-guide.md#画面关键词)） |
| `need` | 这个场景要几条，默认 3 |
| `provider` | `auto` / `coverr` / `pexels` / `pixabay` / `unsplash`，可逗号组合 |
| `orientation` | `portrait` / `landscape` / `any` 的偏好 |
| `people` | `any`（默认，不过滤）/ `asian` / `none` |

运行后会按场景列出：保留了哪些（时长、分辨率、竖/横屏）、排除了哪些及原因（付费、时长不足、画幅不符等）。**把这份清单给用户看一眼**，尤其是用了 AI 生成素材或画面里有人物的条目。

## 筛选参数

| 参数 | 默认 | 用途 |
| --- | --- | --- |
| `--ratio` | `9:16` | 成片比例，决定画幅偏好（9:16、3:4、2:3 偏好竖屏；16:9、4:3 偏好横屏；1:1 不限） |
| `--orientation` | 跟随 `--ratio` | 手动指定偏好；画幅不符的只是排在后面 |
| `--strict-orientation` | 关 | 画幅不符的直接排除 |
| `--min-duration` | 5 | 短于它的视频不要（T4 长镜头建议 8） |
| `--max-duration` | 不限 | 过长的素材不要 |
| `--min-long-side` | 720 | 下载后长边低于它的丢弃；成片是 1080 宽时建议 1080 |
| `--max-pages` / `--page-size` | 3 / 50 | 每个搜索词最多翻几页、每页几条 |
| `--sort` | 相关度 | Coverr 可用 `newest` |
| `--include-premium` | 关 | 默认只取免费素材 |
| `--no-ai` | 关 | 排除站点标注为 AI 生成的素材 |
| `--sleep` | 0.5 | 两次搜索请求之间的间隔，避免触发限流 |

### 人物过滤（可选，默认关闭）

`--people none`（排除画面里有人的）或 `--people asian`（只要亚洲面孔或无人物）。开启后脚本先按标题/标签里的人物词粗筛，再调用视觉模型逐个看封面复核，**会明显变慢**。`--vision off` 只做文字粗筛。用户没有明确要求时不开启。

## 画幅与裁切

- 渲染时所有素材都会按「等比放大到铺满画布 → 居中裁切」处理，不会拉伸变形。
- **竖屏成片（9:16、3:4）用横屏素材时，左右会被裁掉一大半**：只有主体在画面中间的横屏素材才合适。优先取竖屏素材；Coverr 竖屏很少，这类需求更适合用 AI 生成或去 Pexels 按画幅筛。
- 1:1（T2 默认）与 16:9 对画幅不挑剔。
- 帧率不限，渲染时统一为 30fps。带旋转信息的手机视频会自动转正。
- 图片素材会被当作静帧，渲染时做缓慢推近。

## 各模板需要多少素材

| 模板 | 条数 | 每条时长 | 不够时 |
| --- | --- | --- | --- |
| T1 | 1 条（或 1 张图） | 最好 ≥ 15 秒 | 循环播放铺满 |
| T2 | 总时长 ≥ 成片时长（约 60 秒） | 不限 | 从头循环（规划时提醒） |
| T3 | ≥ 台词句数（一句一镜） | ≥ 5 秒 | 从头循环，复用时换起点 |
| T4 | ≈ 成片时长 ÷ 8 秒 | ≥ 8–10 秒，运动舒缓 | 用完就切到下一条；剩不到 1 秒时循环铺满 |

## 已知限制

- **Coverr**：搜索只认英文，多个词按「同时出现」匹配，词越多结果越少；竖屏约占 2–3%；亚洲生活场景少。接口的画幅筛选参数不生效，脚本在下载后按实际宽高筛。`page_size` 上限 100。
- **Pexels 网页端**：没有 API Key 时走网页接口，会被 Cloudflare 拦截。`cf_clearance` 这类校验与签发时的出口 IP 和 UA 绑定，在别的网络环境下即使带着 Cookie 也是 403。
- **Unsplash**：只有照片，不能当视频背景循环使用，只能做静帧。
- 素材站的「相关度」排序并不总是准的：同一个场景搜回来的画面雷同时，换更具体的名词再搜。

## 版权与使用

Coverr、Pexels、Pixabay、Unsplash 的许可都允许商用且不强制署名，具体以各站当前条款为准。画面里有可辨识人物、商标、私有场所时，不要用于人物背书、医疗功效等敏感表达；给客户交付时在交付说明里列出素材来源（索引里有 `page_url`）。站点标注为 AI 生成的素材与付费素材，默认不取或需显式开启。

## 质量门槛

以下任一存在时不得进入规划：

- 素材无法解码、时长为 0，或下载后长边低于阈值（脚本会丢弃并说明）。
- 画面带水印、文字、台标或黑边。
- 缺凭证却没有提醒用户，或用了 `--include-premium` 取到的付费素材而用户不知情。
- 同一场景的全部素材画面雷同（等于只有一个镜头）。
