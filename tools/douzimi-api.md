# douzimi 执行 API 参考（关键帧与分段视频）

## 定位

本文件是 douzimi 服务的正式执行参考，覆盖关键帧（qwen-image-flash）与分段视频（wan2.2-ti2v-5b）的请求／响应结构、任务生命周期、错误处理、重试与下载规范。**本文件以真实调用为准**（记录自 [api-usage-guide.md](../references/api-usage-guide.md) 的实测）；模型名、端点与密钥以 [config/models.js](../config/models.js) 为权威；个别未实测字段（如视频完成态的确切响应结构）会明确标注"以实时 schema 为准"。

执行生成前必须完整读取对应创作指南：

- 关键帧 prompt 规则：[关键帧生成指南](../references/keyframe-generation-guide.md)
- 分段视频 motion prompt：[分段视频生成指南](../references/segment-video-generation-guide.md)
- 人物参考图接入：[人物参考图指南](../references/character-reference-image-guide.md)

## 基础

- **双服务端点（图片与视频是独立服务，各连各的）**：
  - 图片生成（关键帧）：`config.douzimi.image.baseUrl`（当前 `http://192.168.110.88:11445`）
  - 视频生成（分段视频）：`config.douzimi.video.baseUrl`（当前 `http://192.168.110.88:11446`）
- **认证**：各自服务用 `Authorization: Bearer <config.douzimi.image|video.apiKey>`
- **请求格式差异（重要）**：
  - 图片生成：JSON（`Content-Type: application/json`）
  - 视频生成：**必须 multipart/form-data**（JSON 会报 `prompt is required`）
- 图片输入一律传 base64 字符串（不含 `data:image/...;base64,` 前缀）或 multipart 文件字段。

## 生成关键帧（文生图 / 图生图）—— JSON，返回 base64

`POST {baseUrl}/images/generations`

```json
{
  "model": "qwen-image-flash",
  "prompt": "卡通动画风格，一位年轻程序员坐在电脑前，古风书房环境，纯画面无边框",
  "n": 1,
  "size": "576x1024"
}
```

- **图生图（人物参考图接入）**：有关键人物时附 `image` 字段，值为人物参考图的 base64；prompt 开头按真实连接顺序定义"参考图 N 为哪个人物、关键帧中的人物参考图 N 的人物形象"。
- **`size`**：由创建视频时确定的比例映射而来（9:16 → 576x1024 等，见关键帧指南"比例与画幅"）；prompt 中不得出现任何比例词。

**响应（base64，不是 URL）**：

```json
{
  "data": [
    { "b64_json": "<base64 编码的图片数据>", "url": null }
  ]
}
```

保存方式：把 `data[0].b64_json` 用 `Buffer.from(b64, 'base64')` 解码后写入文件（如 `temp/<作品名>/分段01-关键帧.png`）。`url` 通常为 null，不要依赖它。

## 生成分段视频（图生视频）—— multipart + 异步任务

`POST {baseUrl}/video/generations`

**必须使用 multipart/form-data**，不能使用 JSON：

```javascript
const formData = new FormData();
formData.append('model', 'wan2.2-ti2v-5b');
formData.append('prompt', '镜头缓缓推进，程序员专注地敲击键盘，屏幕代码滚动，温馨的工作氛围');
formData.append('duration', '3');
// 关键帧图片作为文件或 base64 字段传入，字段名以实时 schema 为准（常见为 image / image_base64）

const response = await fetch(`${config.douzimi.video.baseUrl}/video/generations`, {
  method: 'POST',
  headers: { 'Authorization': `Bearer ${config.douzimi.video.apiKey}` },  // 不手动设 Content-Type
  body: formData
});
```

**响应（任务对象，不是视频 URL）**：

```json
{
  "id": "task_xxx",
  "task_id": "task_xxx",
  "object": "video",
  "model": "wan2.2-ti2v-5b",
  "status": "queued",
  "progress": 0,
  "created_at": 1786433396,
  "seconds": "4"
}
```

`status` 初始为 `queued`，**视频生成是异步的**，必须轮询任务状态。

## 任务生命周期（异步轮询）

1. **提交**：发起请求，记录 `task_id`、模型、参数、素材编号与请求完整副本。
2. **轮询**：`GET {config.douzimi.video.baseUrl}/tasks/{task_id}`（认证头同上），间隔不小于 5 秒，直到 `status` 进入终态（`succeeded`／`failed` 或等价终态，字段以实时 schema 为准）。超时上限以服务文档为准，不无限轮询。
3. **下载**：终态成功后，从响应中取视频资源（URL 或 base64，字段以实时 schema 为准），**立即下载到当前作品的 `temp/<作品名>/` 文件夹**（如 `分段01.mp4`），不得只记录 URL 不落盘。
4. **记录**：保留模型、参数、素材映射、任务 ID、终态、失败原因与本地路径。

## 错误处理与重试

- **4xx（参数错误、鉴权失败）**：修正后重试，不静默原样重发；鉴权失败先核对 `config/models.js` 密钥与服务状态。
- **`prompt is required`**：视频接口几乎一定是请求格式错误——确认使用的是 multipart/form-data 而不是 JSON。
- **5xx / 网络错误**：指数退避重试（2 秒、4 秒、8 秒，最多 3 次），仍失败时保留完整错误日志并停止，不无限重试。
- **任务非成功终态**：保留任务 ID、请求副本与错误信息，修正真实原因后**重新创建任务**，不把失败任务当作可用结果。
- **不伪造交付**：无资源或下载不完整时，明确说明不存在可下载文件；不得报告任务 ID 冒充交付。

## 下载完整性

- 图片：base64 解码后确认文件存在且大小大于 0；PNG 可解码。
- 视频：下载后确认文件存在且大小大于 0；可被解码（如 ffprobe 验证时长与流）。
- 下载失败重试一次；仍失败保留 URL／任务 ID 并交由用户处理，不生成占位文件。
- 分段视频与关键帧按统一命名规范落盘（见 [视频创建完整流程](../references/video-creation-workflow.md) 的"作品目录结构与文件命名"）。

## 未验证字段与边界

- 视频完成态的响应结构（`succeeded` 时的资源字段名）、任务轮询响应、multipart 中关键帧图片的字段名，以实时 schema 返回值为准，本文件不猜测。
- 图片接口若返回 URL（`url` 非 null）也可直接下载，但按当前实测默认按 `b64_json` 处理。
- 模型更新或服务迁移后先查询 schema 再批量生成。
