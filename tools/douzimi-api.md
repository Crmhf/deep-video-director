# 执行 API 参考（douzimi 网关 + 本地视频服务 + MiniMax 图片）

## 定位

本文件是当前生产路径的正式执行参考，覆盖文本创作、视觉理解、语音转文字、关键帧（MiniMax 文生图与图片编辑）与分段视频（wan2.2-ti2v-5b，本机 vLLM-Omni）的请求／响应、任务生命周期、错误处理、重试与下载规范。**本文件以真实调用为准**；模型名、端点与密钥以 [config/models.js](../config/models.js) 为权威；产物路径以 [config/paths.json](../config/paths.json) 为权威；未实测到的字段会明确标注“以实时 schema 为准”。

执行生成前必须完整读取对应创作指南：

- 关键帧 prompt 规则：[关键帧生成指南](../references/keyframe-generation-guide.md)
- 分段视频 motion prompt：[分段视频生成指南](../references/segment-video-generation-guide.md)
- 人物参考图接入：[人物参考图指南](../references/character-reference-image-guide.md)
- 旁白与音色：[旁白生成指南](../references/voiceover-guide.md) 与 [mimo-tts-guide.md](../references/mimo-tts-guide.md)（mimo 走 `/v1/chat/completions`，不在本文件范围）

## 服务与认证总览

| 能力 | 服务 | 端点 | 认证 |
| --- | --- | --- | --- |
| 文本创作 / 视觉理解 | douzimi 网关 | `POST {douzimi.baseUrl}/chat/completions` | `Bearer {douzimi.apiKey}` |
| 语音转文字 | mimo | `POST {mimo.baseUrl}/v1/chat/completions`（`input_audio` 部件） | `Bearer {mimo.apiKey}` |
| 语音转文字（交叉复核） | MiniMax 语音 | `POST {speech.baseUrl}/speech_to_text`（`asr-1.0`） | `Bearer {speech.apiKey}` |
| 同步语音合成（TTS 降级） | MiniMax 语音 | `POST {speech.baseUrl}/t2a_v2`（`speech-2.8-hd` / `speech-2.8-turbo`） | `Bearer {speech.apiKey}` |
| 分段视频（图生视频） | **本地视频服务** | `POST {videoLocal.baseUrl}/videos` | **不需要** |
| 分段视频任务轮询 | **本地视频服务** | `GET {videoLocal.baseUrl}/videos/{video_id}` | **不需要** |
| 分段视频下载 | **本地视频服务** | `GET {videoLocal.baseUrl}/videos/{video_id}/content` | **不需要** |
| 关键帧文生图 | MiniMax 图片 | `POST {image.baseUrl}/images/generations` | `Bearer {image.apiKey}` |
| 关键帧图片编辑 | MiniMax 图片 | `POST {image.baseUrl}/images/edits` | 同上 |
| 旁白 TTS | mimo | `POST {mimo.baseUrl}/v1/chat/completions` | `Bearer {mimo.apiKey}` |

要点：

- 关键帧、分段视频、文本视觉分属**三个不同服务**，baseUrl 与密钥各自独立，不要混用。
- **分段视频走本机**：`config.videoLocal.baseUrl`（默认 `http://127.0.0.1:11446/v1`），由 docker 容器 `vllmomni11446` 提供，跑的就是 `wan2.2-ti2v-5b`——同一个模型，不必再出公网绕一圈。服务未启用 `--api-key`，**不需要认证头**。
- 图片接口是**同步**接口，返回图片 URL；视频接口是**异步**任务，返回任务 `id`。
- 背景音乐没有配置生成服务，需要时由用户提供音频文件。

## 产物目录约定

路径由 [config/paths.json](../config/paths.json) 统一定义（`videoRoot` 是本机绝对路径，该文件不纳入版本库）：

```
<videoRoot>/<YYYYMMDD>/<作品名>/
├── temp/
│   ├── images/       # 关键帧 PNG
│   ├── videos/       # 分段 MP4
│   ├── audio/        # 旁白 WAV + 背景音乐 MP3
│   ├── subtitles/    # SRT 字幕
│   └── docs/         # Prompt / 讲稿 Markdown
└── <作品名>-成片-vN.mp4    # 成片，版本号递增
```

Node 侧用 `config/paths.js`，Python 侧用 `config/paths.py`，两者读同一份 JSON。


## 文本创作与视觉理解

`POST {douzimi.baseUrl}/chat/completions`

模型取 `config.douzimi.models`：`text`（qwen3.8-27b，文本创作）、`textSmall`（qwen3.5-9b，小文本）、`vision`（qwen3vl-8b，视觉理解）。

```json
{
  "model": "qwen3.5-9b",
  "messages": [{ "role": "user", "content": "把这段旁白拆成 3 秒一句的子句" }],
  "max_tokens": 800
}
```

视觉理解使用 OpenAI 兼容的 `image_url` data URL：

```json
{
  "model": "qwen3vl-8b",
  "messages": [{
    "role": "user",
    "content": [
      { "type": "text", "text": "用一句话描述这张关键帧" },
      { "type": "image_url", "image_url": { "url": "data:image/jpeg;base64,<base64>" } }
    ]
  }]
}
```

实测：`qwen3.5-9b` 与 `qwen3vl-8b` 正常返回；`qwen3.8-27b` 多次返回 `upstream error: do request failed`。遇到该错误先重试一次，仍失败则回退 `textSmall`，并在交付说明中记录实际使用的模型。

## 语音转文字（mimo-v2.5-asr）

`POST {mimo.baseUrl}/v1/chat/completions`，JSON 请求：

- `model`: `mimo-v2.5-asr`
- `messages[0].content`: 含且只含一个 `input_audio` 部件，`{"type": "input_audio", "input_audio": {"data": "<base64>", "format": "wav"}}`

响应文本在 `choices[0].message.content`。

**结果不确定时交叉复核**：mimo ASR 报错（重试仍失败）、返回空内容或转写与预期差距过大时，改用 MiniMax `asr-1.0`（`POST {speech.baseUrl}/speech_to_text`，multipart，`model=asr-1.0`，`file=@音频`，响应 `{text, duration, trace_id}`）复核，两个引擎结论都记录在质检报告里。

旧路径 `POST {douzimi.baseUrl}/audio/transcriptions`（`qwen3-asr`）在 2026-12-04 起上游持续 `500 do_request_failed`，不再作为正式复核路径。

## 生成关键帧（文生图）—— 同步，返回 URL

`POST {image.baseUrl}/images/generations`

```json
{
  "model": "MiniMax-H3-Image",
  "prompt": "卡通动画风格，一位年轻程序员坐在电脑前，古风书房环境，纯画面无边框",
  "n": 1,
  "size": "720x1280"
}
```

- **`size` 是唯一精确的画幅控制方式**：实测 `size: "720x1280"` 精确返回 720x1280；`width`/`height` 与 `aspect_ratio` 都不精确（分别返回 4736x3552、3072x5472），不要使用。
- **面积限制**：`size` 面积必须在 655,360 ~ 20,000,000 像素之间。`576x1024`（589,824）会被拒绝，报 `area must be between 655360 and 20000000`。
- 比例到 `size` 的映射见[关键帧生成指南](../references/keyframe-generation-guide.md)；prompt 中不得出现任何比例词。
- 高速版把 `model` 换成 `MiniMax-H3-Image-Highspeed`，参数与限制相同。

**响应（URL，不是 base64）**：

```json
{
  "created": 1796375081,
  "data": [
    { "url": "https://hailuo-image-algeng-data.oss-cn-...", "size": "720x1280", "revised_prompt": "..." }
  ],
  "output_format": "...",
  "usage": {},
  "request_id": "..."
}
```

保存方式：**立即**用 `data[0].url` 下载到当前作品的 `<videoRoot>/<YYYYMMDD>/<作品名>/temp/images/`（如 `分段01-关键帧.png`），确认文件存在且大小大于 0。`revised_prompt` 是模型改写后的提示词，记录备查，不要当作原始 prompt 使用。

## 关键帧图生图（人物参考图接入）—— multipart

`POST {image.baseUrl}/images/edits`，multipart/form-data：

- `model`: `MiniMax-H3-Image`
- `prompt`: 关键帧 prompt，开头按真实连接顺序定义“参考图 N 为哪个人物”
- `size`: 与文生图同一取值
- `image`: 参考图文件，1~16 张，重复使用同名字段即可（`image=@a.png`、`image=@b.png`；`image[]` 同样可用）

实测单张与多张参考图均返回 200，且 `size` 生效（720x1280）。响应结构与文生图一致（`data[0].url`），同样必须立即下载。

## 生成分段视频（图生视频）—— 本地服务，multipart + 异步任务

`POST {videoLocal.baseUrl}/videos`（默认 `http://127.0.0.1:11446/v1`）

```javascript
const formData = new FormData();
formData.append('model', 'wan2.2-ti2v-5b');
formData.append('prompt', '镜头缓缓推进，程序员专注地敲击键盘，屏幕代码滚动');
formData.append('seconds', '3');
formData.append('size', '720x1280');
formData.append('input_reference', new Blob([fs.readFileSync(keyframePath)]), 'keyframe.png');

const response = await fetch(`${config.videoLocal.baseUrl}/videos`, {
  method: 'POST',
  body: formData   // 不手动设 Content-Type；本地服务不需要 Authorization 头
});
```

**响应（任务对象，不是视频 URL）**：

```json
{
  "model": "wan2.2-ti2v-5b",
  "prompt": "镜头缓缓推进，程序员专注地敲击键盘，屏幕代码滚动",
  "id": "video_gen_xxx",
  "object": "video",
  "status": "queued",
  "size": "720x1280",
  "progress": 0,
  "seconds": "3",
  "quality": "default",
  "completed_at": null,
  "created_at": 1796396698,
  "error": null,
  "media_type": "video/mp4"
}
```

**本地服务与旧网关的差异（别照抄网关那套）**：

| 环节 | 旧网关 | 本地服务 |
| --- | --- | --- |
| 提交 | `POST /videos` | `POST /videos`（相同） |
| 轮询端点 | `GET /video/generations/{id}` | **`GET /videos/{id}`** |
| 状态位置 | `body.data.status`（外层还会套一层 `data.data`） | **`body.status` 在顶层** |
| 状态词 | `IN_PROGRESS` / `SUCCESS` / `FAILURE` | **`queued` / `in_progress` / `completed` / `failed`** |
| 下载 | `result_url` 或 `/videos/{id}/content` | **只有 `/videos/{id}/content`**（响应体里没有 `url` 字段） |
| 鉴权 | `Bearer` 头 | **不需要** |
| 队列满 | 无 | **429 + `Retry-After: 120`**（准入层拦截） |

- 任务 id 字段是 `id`（形如 `video_gen_<uuid>`），没有 `task_id`。
- 进度 `progress` 是 0–100 的整数，比网关的百分比字符串可信。
- **`size` 会被对齐到 32 的倍数**：请求 `1280x720` 实际输出 **1280x704**、**24fps**（与请求帧率无关）；`720x1280` → `704x1280`。后期合成按 704→720 Lanczos 微拉伸（约 2%，动画不可感知）或以 704 原生高度剪辑。关键帧是 720x1280 时，pipeline 会把输入图 resize 到 704x1280。
- 本地只支持 **9:16 与 16:9** 两个桶（`config.videoLocal.supportedSizes`）。`config.video.ratios` 里的 4:3 / 3:4 / 1:1 只能用于关键帧图片，用作视频请求会落到 832x480，比例跑偏。

**队列满（429）**：准入层在途量达到 `maxDepth`（默认 3）时拒绝新提交，响应头带 `Retry-After`（实测 120 秒）。按该值退避后重试，不要当成失败直接退出。

**参考图是否真正生效**：先只提交 1 个分段，下载后比对首帧与关键帧，确认画面确实以关键帧为起始画面，再批量提交。

## 任务生命周期（异步轮询）

1. **提交**：记录任务 `id`、模型、参数、素材编号与请求完整副本。
2. **轮询**：`GET {videoLocal.baseUrl}/videos/{video_id}`，间隔不小于 5 秒，直到进入成功或失败终态。

> **实测（2026-12-04，本地服务）**：`wan2.2-ti2v-5b` 可用，**慢但进度可信**——`progress` 从 0 单调涨到 100。5 秒片段单段生成约 **465 秒**（`inference_time_s`），峰值显存 **45G**（`peak_memory_mb ≈ 45168`）。轮询上限按 **45 分钟**设（`config.videoLocal.poll.timeoutMs`），单任务 10 分钟无进展不算失败。

```json
{
  "model": "wan2.2-ti2v-5b",
  "id": "video_gen_xxx",
  "object": "video",
  "status": "completed",
  "size": "1280x720",
  "progress": 100,
  "seconds": "5",
  "quality": "default",
  "completed_at": 1796397163,
  "created_at": 1796396698,
  "error": null,
  "media_type": "video/mp4",
  "file_name": "video_gen_xxx.mp4",
  "inference_time_s": 464.56,
  "stage_durations": { "queue_wait_ms": 0.17, "stage_0_gen_ms": 463153.8 },
  "peak_memory_mb": 45168.0
}
```

3. **下载**：`GET {videoLocal.baseUrl}/videos/{video_id}/content` 直接返回视频字节流，**立即**落盘到 `<videoRoot>/<YYYYMMDD>/<作品名>/temp/videos/分段NN.mp4`，不得只记录任务 ID 不落盘。
4. **记录**：保留模型、参数、素材映射、任务 ID、终态、失败原因与本地路径。

**视频落在容器内 `/tmp/storage/<video_id>`，没有挂载到宿主机**——容器重建即丢失。下载是唯一可靠的取回方式，拿到成功终态就立刻下载。

## 错误处理与重试

- **4xx（参数错误、鉴权失败）**：修正后重试，不静默原样重发；图片/语音服务的鉴权失败先核对 `config/models.js` 密钥与服务状态。
- **本地服务连不上（ECONNREFUSED / ETIMEDOUT）**：容器没起。先 `cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d` 再重试；该容器 `restart: "no"`，整机重启后不会自动拉起。
- **视频 429（队列满）**：读 `Retry-After` 退避后重试，不要当成失败。
- **图片 `area must be between 655360 and 20000000`**：`size` 面积不合法，改用 `config.video.ratios` 中的映射值。
- **图片 `unknown model "..."`**：模型名不在该服务支持列表内，核对 `config.image.models`。
- **视频 `prompt is required`**：请求格式错误，确认使用 multipart/form-data。
- **`upstream error: do request failed` / `do_request_failed`**：网关上游通道异常（文本/视觉），指数退避重试（2 秒、4 秒、8 秒，最多 3 次）；仍失败时保留完整错误日志并停止，不无限重试，也不静默换模型或平台。
- **任务非成功终态**：保留任务 ID、请求副本与错误信息，修正真实原因后**重新创建任务**，不把失败任务当作可用结果。
- **不伪造交付**：无资源或下载不完整时，明确说明不存在可下载文件；不得报告任务 ID 冒充交付。

## 下载完整性

- 图片：从 `data[0].url` 下载后确认文件存在且大小大于 0，PNG/JPG 可解码。
- 视频：下载后确认文件存在且大小大于 0；可用 ffprobe 验证时长与流。
- 下载失败重试一次；仍失败保留任务 ID 并交由用户处理，不生成占位文件。
- 分段视频与关键帧按统一命名规范落盘（见 [视频创建完整流程](../references/video-creation-workflow.md) 的“作品目录结构与文件命名”）。

## 实测可用性快照（2026-12-04）

| 能力 | 模型 | 结果 |
| --- | --- | --- |
| 文本（小文本） | qwen3.5-9b | ✅ 正常返回 |
| 文本（创作） | qwen3.8-27b | ❌ 多次 `upstream error: do request failed` |
| 视觉理解 | qwen3vl-8b | ✅ 正常返回（`image_url` data URL） |
| 语音转文字 | mimo-v2.5-asr | ✅ 正常返回（`input_audio` 部件） |
| 语音转文字（网关旧路径） | qwen3-asr | ❌ 上游 `500 do_request_failed`，改走 mimo |
| 分段视频提交 | wan2.2-ti2v-5b（本地） | ✅ 返回任务 `id`（`POST {videoLocal.baseUrl}/videos`） |
| 分段视频终态 | wan2.2-ti2v-5b（本地） | ✅ `status: "completed"`、`progress: 100`，5 秒片段单段约 465s |
| 分段视频下载 | wan2.2-ti2v-5b（本地） | ✅ `GET {videoLocal.baseUrl}/videos/{id}/content` 返回 MP4 字节流 |
| 分段视频准入 | — | ⚠️ 在途量达 3 时返回 429 + `Retry-After: 120`，需退避重试 |
| 关键帧文生图 | MiniMax-H3-Image | ✅ 返回 URL，`size` 精确 |
| 关键帧图片编辑 | MiniMax-H3-Image | ✅ 返回 URL，1~16 张参考图、`size` 生效 |
| 旁白 TTS | mimo-v2.5-tts 系列 | ✅ 三个模型在 `token-plan-cn` 端点实测可用；同一密钥在 `api.xiaomimimo.com` 返回 401（`tp-` 密钥必须配区域端点） |
| 同步语音合成（TTS 降级） | speech-2.8-hd / speech-2.8-turbo | ✅ 实测 200；`sample_rate` 只接受 32000，`output_format=hex` 须按 hex 解码 |
| 语音转文字（交叉复核） | asr-1.0 | ✅ 实测 200，与 mimo ASR 同一音频转写一致 |
| 背景音乐 | — | 未配置生成服务，由用户提供音频 |
| 网关图片模型 | qwen-image-flash / qwen-image-edit | 不作为正式路径（flash 上游异常；图片统一走 MiniMax） |
| 网关视频模型 | minimax-h3 | ❌ `do_request_failed`，不使用 |
| 网关音乐模型 | minimax-music3 | ❌ 网关无音乐路由（404 Invalid URL），不使用 |

## 未验证字段与边界

- 参考图在 `/videos` 路径下是否真正参与生成，需通过单段成片比对首帧确认。
- 图片接口若返回 URL 以外的形式（如 base64），按实时返回处理。
- 模型更新或服务迁移后先查询 schema 再批量生成。
- 本地服务的 `/v1/videos`（**列表**）目前也被准入层拦截（nginx 的 `location = /v1/videos` 对 GET 同样生效），队列满时列表查询会返回 429。轮询单个任务（`/v1/videos/{id}`）不受影响。若要用列表接口，需先把列表查询挪到不带 `auth_request` 的 location。
