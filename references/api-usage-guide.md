# API 使用指南（实测调用记录）

## 概述

本文档记录视频构建过程中各个 API 的**实测调用记录**（含踩过的坑），供溯源与排查。

> **正式执行以权威文档为准**：关键帧、分段视频、文本、视觉与语音转文字 → [执行 API 参考](../tools/douzimi-api.md)；mimo TTS → [mimo-tts-guide.md](mimo-tts-guide.md)。本文件只记录实测结果与历史问题；macOS `say` 仅作无密钥时的临时兜底，不作为正式路径。

## 1. MiniMax 图片生成（关键帧文生图）

### 端点
```
POST https://api.minimax.cn/v1/images/generations
```

### 请求格式
```json
{
  "model": "MiniMax-H3-Image",
  "prompt": "图片描述",
  "n": 1,
  "size": "720x1280"
}
```

### 响应格式
返回图片 URL（不是 base64）：
```json
{
  "created": 1796375081,
  "data": [{ "url": "https://hailuo-image-algeng-data.oss-cn-...", "size": "720x1280", "revised_prompt": "..." }],
  "output_format": "...",
  "usage": {},
  "request_id": "..."
}
```

### 实测结论
- `size` 精确生效：请求 `720x1280` 返回 `720x1280`；`1024x1024` 返回 `1024x1024`。
- `width`/`height` 不精确：请求 720x1280 返回 4736x3552。
- `aspect_ratio` 不精确：请求 `9:16` 返回 3072x5472。
- 面积下限：`576x1024` 被拒，报 `area must be between 655360 and 20000000`。
- 模型名只接受 `MiniMax-H3-Image` 与 `MiniMax-H3-Image-Highspeed`，其他名称报 `unknown model`。

## 2. MiniMax 图片编辑（人物参考图接入）

### 端点
```
POST https://api.minimax.cn/v1/images/edits
```

### 请求格式（multipart/form-data）
- `model`: `MiniMax-H3-Image`
- `prompt`: 编辑描述
- `size`: 与文生图同一取值
- `image`: 参考图文件，1~16 张，重复同名字段（`image[]` 亦可）

### 实测结论
- 单张与多张参考图均返回 200。
- `size` 生效（请求 720x1280 返回 720x1280）。
- 响应结构与文生图一致（`data[0].url`）。

## 3. 本地分段视频

分段视频走本机 vLLM-Omni（docker `vllmomni11446`），跑的就是 `wan2.2-ti2v-5b` 本身，请求不出本机。

### 端点
```
POST http://127.0.0.1:11446/v1/videos                    # 图生视频（带 input_reference）
GET  http://127.0.0.1:11446/v1/videos/{video_id}         # 轮询（status 在顶层）
GET  http://127.0.0.1:11446/v1/videos/{video_id}/content # 下载 MP4
```

### 请求格式（必须 multipart/form-data）
- `model`: `wan2.2-ti2v-5b`
- `prompt`: 视频描述文本
- `seconds`: 视频时长（秒）
- `size`: 画幅，如 `720x1280`
- `input_reference`: 关键帧图片文件

不需要认证头（服务未启用 `--api-key`）。

### 响应格式
```json
{
  "model": "wan2.2-ti2v-5b",
  "id": "video_gen_xxx",
  "object": "video",
  "status": "queued",
  "size": "720x1280",
  "progress": 0,
  "seconds": "3",
  "quality": "default",
  "created_at": 1796396698,
  "error": null,
  "media_type": "video/mp4"
}
```

### 实测结论
- `/videos` 接受 `input_reference`；任务 id 字段是 `id`，**没有** `task_id`。
- 轮询 `GET /videos/{video_id}` 的 `status` **在响应顶层**（不是 `body.data.status`）；状态词为 `queued` / `in_progress` / `completed` / `failed`。
- 成功响应里**没有** `url` 字段，下载只能走 `/videos/{video_id}/content`。
- 请求 `size=1280x720` 实际输出 **1280x704**（高度对齐 32 的倍数）、固定 24fps。
- 5 秒片段单段生成约 **465 秒**、峰值显存 45G；轮询上限按 45 分钟设。
- 队列满时提交返回 **429 + `Retry-After: 120`**（准入上限 3），需退避重试。
- 视频落在容器内 `/tmp/storage/<id>`，未挂载到宿主机，**拿到终态要立刻下载**。
- 服务未起时先 `cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d`。

## 4. douzimi 文本与视觉

### 端点
```
POST http://cf.douzimi.com:58728/v1/chat/completions
```

### 实测结论
- `qwen3.5-9b`：正常返回。
- `qwen3vl-8b`：正常返回，图片以 `image_url` data URL 传入。
- `qwen3.8-27b`：多次返回 `upstream error: do request failed`（上游通道异常）。

## 5. mimo 语音转文字（正式路径）

### 端点
```
POST https://token-plan-cn.xiaomimimo.com/v1/chat/completions
```

### 请求格式（JSON）
- `model`: `mimo-v2.5-asr`
- `messages[0].role`: `user`
- `messages[0].content`: 数组，含且只含一个 `input_audio` 部件
- `input_audio.data`: 音频的 base64（不含 data URL 前缀）
- `input_audio.format`: `wav` 或 `mp3`

```json
{
  "model": "mimo-v2.5-asr",
  "messages": [{ "role": "user", "content": [{ "type": "input_audio", "input_audio": { "data": "<base64>", "format": "wav" } }] }]
}
```

### 响应格式
```json
{ "choices": [{ "message": { "role": "assistant", "content": "今天阳光正好，我们一起走向远方。" } }] }
```

转写文本在 `choices[0].message.content`。

### 已知错误
- `ASR requires exactly one input_audio part, found: 0`：content 部件类型写错，必须用 `type: "input_audio"`。
- `input_audio.format must be one of: wav, mp3`：format 只能取这两个值。
- `messages[0] user content: input_audio is invalid`：data 必须是纯 base64 字符串，不能是裸 base64 以外的格式。

### 旧路径（douzimi 网关 qwen3-asr）状态
`POST {douzimi.baseUrl}/audio/transcriptions` 仍保留在网关，但 2026-12-04 起上游持续返回 `500 do_request_failed`，不再作为正式复核路径。

### 降级复核（MiniMax asr-1.0）
mimo ASR 结果**不确定**（服务报错重试仍失败、返回空内容、或转写与预期差距过大无法判断）时，用 MiniMax `asr-1.0` 交叉复核：

```
POST https://api.minimax.cn/v1/speech_to_text     # multipart/form-data
Authorization: Bearer {speech.apiKey}
model=asr-1.0   file=@音频文件（wav/mp3）
```

响应：`{"text": "...", "duration": 26.325, "trace_id": "..."}`。

**2026-12-04 实测**：与 mimo ASR 对同一 48kHz WAV 转写结果一致（均正确识别），返回 200。单次请求音频时长上限 500 秒。

## 6. mimo TTS

- 正确调用方式：`POST {mimo.baseUrl}/v1/chat/completions`，文本放 `assistant` 消息，风格指令放 `user` 消息，音色在 `audio.voice`。
- 不使用 `/v1/audio/speech`（该路径在 mimo 侧 404）。
- **2026-12-04 实测**：`config` 中的 Token Plan 密钥在 `token-plan-cn.xiaomimimo.com` 上三个模型全部可用（`mimo-v2.5-tts`、`mimo-v2.5-tts-voicedesign`、`mimo-v2.5-tts-voiceclone` 均返回 200 与 base64 音频，Bearer 与 `api-key` 两种认证头都可）。同一密钥在 `api.xiaomimimo.com` 返回 401。
- Token Plan（`tp-` 开头）密钥必须使用对应区域端点，国内为 `token-plan-cn`；官方协议禁止把该密钥用于公网中转服务，违规会被封禁。

### 降级：MiniMax 同步语音合成（TTS 不确定时兜底）
mimo TTS 无法确定效果（连续重试仍不达标、服务不可用）时，用 MiniMax 同步语音合成兜底：

```
POST https://api.minimax.cn/v1/t2a_v2            # JSON
Authorization: Bearer {speech.apiKey}
{
  "model": "speech-2.8-hd",            // 或 speech-2.8-turbo（更快）
  "text": "要合成的文本（单次 ≤10000 字符）",
  "stream": false,
  "voice_setting": { "voice_id": "male-qn-qingse", "speed": 1, "vol": 1, "pitch": 0 },
  "audio_setting": { "sample_rate": 32000, "bitrate": 128000, "format": "wav", "channel": 1 },
  "output_format": "hex"
}
```

**2026-12-04 实测**：
- `speech-2.8-hd` 与 `speech-2.8-turbo` 均返回 200 与可用音频。
- `audio_setting.sample_rate` **只接受 32000**：传 48000 报 `2013 invalid params: sample_rate`。
- `output_format: "hex"` 时 `data.audio` 是十六进制字符串，须按 hex 解码落盘（不是 base64）。
- 落盘后用 ffprobe 验证：`pcm_s16le / 32000Hz / 单声道`。
- 文档：[同步语音合成](https://platform.minimaxi.com/docs/guides/speech-t2a-websocket)（单次最长 10,000 字符）。

## 7. 已移除或不可用的能力

- **MiniMax 音乐（旧 `music-2.6`）**：旧密钥返回 `invalid api key`；新密钥返回 `410 This Music API is no longer available to new users`。已按用户要求从配置中移除，背景音乐改为用户提供。
- **网关 `minimax-music3`**：网关没有音乐路由（`/v1/music_generation`、`/v1/music/generations`、`/v1/audio/music` 均 404 Invalid URL）。
- **网关 `qwen3-tts` 系列**：`/v1/audio/speech` 上游 404；网关也没有 mimo 通道（`mimo-v2.5-tts` 返回 503 `No available channel`）。TTS 统一走 mimo 官方端点。
- **网关图片模型**：`qwen-image-flash` 上游异常；`qwen-image-edit` 可用但图片统一走 MiniMax，不作为正式路径。

## 常见问题

### Q1: 图片接口报 `area must be between 655360 and 20000000`
**A**: `size` 面积不合法，使用 `config.video.ratios` 中的映射值（最小 1024x768 级别）。

### Q2: 图片接口报 `unknown model "..."`
**A**: MiniMax 图片服务只接受 `MiniMax-H3-Image` 与 `MiniMax-H3-Image-Highspeed`。

### Q3: 视频接口返回 `prompt is required`
**A**: 必须使用 `multipart/form-data`，不能使用 JSON。

### Q4: 文本模型返回 `upstream error: do request failed`
**A**: 上游通道异常；重试一次，仍失败则回退 `qwen3.5-9b` 并记录实际使用的模型。

### Q5: mimo TTS 返回 `Invalid API Key`
**A**: 密钥失效或区域端点不匹配；`tp-` 开头密钥必须配 `token-plan-cn.xiaomimimo.com`，并确认密钥未被封禁。
