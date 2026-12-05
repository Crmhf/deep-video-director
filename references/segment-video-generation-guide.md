# 分段视频生成指南

## 概述

分段视频是根据关键帧图片生成的短视频片段，每段 2-5 秒。这些片段将作为最终视频的基础素材。

## 模型配置

- **模型服务**: **本地视频服务**（`config.videoLocal`，本机 vLLM-Omni，docker `vllmomni11446`）
- **API 端点**: `POST {config.videoLocal.baseUrl}/videos`（以 `config.videoLocal.endpoints.submit` 为准）
- **模型名称**: `wan2.2-ti2v-5b`（以 `config.videoLocal.models.video` 为准；服务侧 `--served-model-name` 同名）
- **任务轮询**: `GET {config.videoLocal.baseUrl}/videos/{video_id}`（`status` 在**响应顶层**）
- **视频下载**: `GET {config.videoLocal.baseUrl}/videos/{video_id}/content`
- **鉴权**: **不需要**（本地服务未启用 `--api-key`）
- **输入**: 关键帧图片（`input_reference`）+ motion prompt
- **输出**: MP4 视频（异步任务，成功终态后下载）

> 本地服务跑的就是 `wan2.2-ti2v-5b` 本身（`GET {videoLocal.baseUrl}/models` 返回该 id），请求不出本机，不需要再经公网网关。

## 输入规范

### 图片要求

- **格式**: PNG 或 JPG
- **分辨率**: 与关键帧 `size` 一致（如 720x1280）
- **内容**: 清晰的关键帧图片

### Prompt 编写原则

1. **描述动作和运动**：起始状态、运动方向和速度、结束状态。
2. **镜头运动**：固定镜头、推拉镜头、平移镜头、旋转镜头。
3. **Prompt 结构**：
   ```
   [镜头运动]，[主体动作]，[场景变化]，[氛围描述]
   ```

### 示例 Prompt

```
镜头缓缓推进，程序员专注地敲击键盘，屏幕代码滚动，窗外月光轻洒，温馨的工作氛围
```

## API 调用

```javascript
const config = require('./config/models.js');
const fs = require('fs');

async function submitSegmentVideo(keyframePath, prompt, seconds, size) {
  const formData = new FormData();
  formData.append('model', config.videoLocal.models.video);
  formData.append('prompt', prompt);
  formData.append('seconds', String(seconds));
  formData.append('size', size);
  formData.append('input_reference', new Blob([fs.readFileSync(keyframePath)]), 'keyframe.png');

  const response = await fetch(`${config.videoLocal.baseUrl}/videos`, {
    method: 'POST',
    body: formData   // 不手动设 Content-Type；本地服务不需要 Authorization 头
  });
  const data = await response.json();
  return data.id;  // 异步任务，需轮询状态
}
```

### 提交端点只有一个

本地服务只提供 `/videos` 一条提交路径（网关时代的 `/video/generations` 在本地不存在）。带关键帧的图生视频用 `input_reference` 字段，与网关时代一致。

## 任务轮询与下载

生成是**异步任务**：提交后轮询 `GET {config.videoLocal.baseUrl}/videos/{video_id}`，间隔不小于 5 秒；`status` 进入 `completed` 后取视频资源。

- **`status` 在响应顶层**，不是 `body.data.status`——写错会永远读到空值、轮询到超时。
- 状态词只有四个：`queued` / `in_progress` / `completed` / `failed`。
- **下载只有一条路**：`GET {config.videoLocal.baseUrl}/videos/{video_id}/content` 返回 MP4 字节流。响应体里**没有** `url` 字段，别去找。
- 队列满时提交返回 **429 + `Retry-After`**（实测 120 秒），按该值退避重试。
- **先做单段验证**：先提交 1 个分段，下载后比对首帧与关键帧，确认无误再批量提交。
- 完整请求／响应、任务生命周期、错误处理与下载规范见 [执行 API 参考](../tools/douzimi-api.md)。

## 时长控制

| 分段类型 | 时长 | 旁白子句（中文） | 适用场景 |
| --- | --- | --- | --- |
| 短片段 | 2秒 | 约 8–12 字 | 快速切换、动作分解 |
| 中片段 | 3秒 | 约 12–15 字 | 标准叙事、对话场景 |
| 长片段 | 5秒 | 约 20–25 字 | 情感表达、场景展示 |

一个分段对应一个旁白子句、一个关键帧与一段旁白音频，编号一一对齐；全片尽量统一档位，避免相邻分段文字量差异过大导致语速波动。

## 运镜技巧

### 1. 固定镜头
```
固定镜头，主体保持静止，背景缓慢变化
```
适用：对话、静态展示。

### 2. 推镜头
```
镜头缓缓推进，聚焦主体细节
```
适用：强调重点、情感渲染。

### 3. 拉镜头
```
镜头缓缓拉远，展现全貌
```
适用：揭示环境、交代空间。

### 4. 平移镜头
```
镜头从左向右平移，展现连续场景
```
适用：跟随主体、横向展开。

## 输出管理

- **文件命名**: 按[视频创建完整流程](video-creation-workflow.md)的统一规范，如 `分段01.mp4`（Cinematic Drama 为 `节拍01-段1.mp4`）
- **存储位置**: 当前作品的 `<videoRoot>/<YYYYMMDD>/<作品名>/temp/videos/` 文件夹（`videoRoot` 见 `config/paths.json`）
- **格式**: MP4（实际分辨率会被对齐到 32 的倍数：`720x1280` → `704x1280`，`1280x720` → `1280x704`，固定 24fps）

## 质量检查

1. **动作流畅性**: 动作自然流畅
2. **画面稳定性**: 避免过度抖动
3. **与关键帧一致性**: 首帧与关键帧一致，视觉连贯
4. **时长准确性**: 符合所选档位

## 常见问题

### 问题 1：动作不自然
**解决方案**: 使用更具体的动作描述，避免抽象词汇。

### 问题 2：画面抖动
**解决方案**: 添加“稳定镜头”等描述。

### 问题 3：与关键帧差异大
**解决方案**: 确认用的是 `/videos` + `input_reference`；在 prompt 中强调“保持与参考图一致的风格”。

### 问题 4：返回 `prompt is required`
**解决方案**: 请求格式错误，必须使用 multipart/form-data。

### 问题 5：轮询一直读不到状态
**解决方案**: 读的是 `body.data.status`（网关形状）而本地是 `body.status`，改过来。另一个常见原因是服务没起——`cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d`。

### 问题 6：提交返回 429
**解决方案**: 准入层队列已满（上限 3）。读 `Retry-After` 退避后重试，不要当成失败直接放弃。

### 问题 7：任务长时间停在 `in_progress`
**解决方案**: 属正常生成耗时——5 秒片段单段约 465 秒。轮询上限按 45 分钟设（`config.videoLocal.poll.timeoutMs`），单任务 10 分钟无进展不算失败。仍超时就保留任务 ID 与请求副本，按 [执行 API 参考](../tools/douzimi-api.md) 的重试规则处理，不要把未完成任务当作可用结果。
