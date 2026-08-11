# 分段视频生成指南

## 概述

分段视频是根据关键帧图片生成的短视频片段，每段 2-5 秒。这些片段将作为最终视频的基础素材。

## 模型配置

- **模型服务**: douzimi（视频服务，直连内网端点）
- **API 端点**: `http://192.168.110.88:11446`（以 `config.douzimi.video.baseUrl` 为准）
- **模型名称**: `wan2.2-ti2v-5b`（以 `config.douzimi.video.model` 为准）
- **输入**: 关键帧图片
- **输出**: MP4 视频

## 输入规范

### 图片要求

- **格式**: PNG 或 JPG
- **分辨率**: 至少 512x512
- **内容**: 清晰的关键帧图片

### Prompt 编写原则

1. **描述动作和运动**：
   - 起始状态
   - 运动方向和速度
   - 结束状态

2. **镜头运动**：
   - 固定镜头
   - 推拉镜头
   - 平移镜头
   - 旋转镜头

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

async function submitSegmentVideo(keyframePath, prompt, duration) {
  // 视频接口必须使用 multipart/form-data；关键帧图片作为文件字段传入（字段名以实时 schema 为准）
  const formData = new FormData();
  formData.append('model', config.douzimi.video.model);
  formData.append('prompt', prompt);
  formData.append('duration', String(duration));
  formData.append('image', new Blob([fs.readFileSync(keyframePath)]), 'keyframe.png');

  const response = await fetch(`${config.douzimi.video.baseUrl}/video/generations`, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${config.douzimi.video.apiKey}` },  // 不手动设 Content-Type
    body: formData
  });
  const data = await response.json();
  return data.task_id;  // 返回任务 ID，生成是异步的，需轮询状态
}
```

生成是**异步任务**：提交后轮询 `GET {baseUrl}/tasks/{task_id}`，`status` 进入成功终态后取视频资源下载到 `temp/<作品名>/`。完整请求／响应、任务生命周期、错误处理与下载规范见 [douzimi 执行 API 参考](../../tools/douzimi-api.md)。

## 时长控制

| 分段类型 | 时长 | 旁白子句（中文） | 适用场景 |
|---------|------|------|---------|
| 短片段 | 2秒 | 约 8–12 字 | 快速切换、动作分解 |
| 中片段 | 3秒 | 约 12–15 字 | 标准叙事、对话场景 |
| 长片段 | 5秒 | 约 20–25 字 | 情感表达、场景展示 |

一个分段对应一个旁白子句、一个关键帧与一段旁白音频，编号一一对齐；全片尽量统一档位，避免相邻分段文字量差异过大导致语速波动。

## 运镜技巧

### 1. 固定镜头
```
固定镜头，主体保持静止，背景缓慢变化
```
适用：对话、静态展示

### 2. 推镜头
```
镜头缓缓推进，聚焦主体细节
```
适用：强调重点、情感渲染

### 3. 拉镜头
```
镜头缓缓拉远，展现全貌
```
适用：场景转换、环境展示

### 4. 平移镜头
```
镜头从左向右平移，展现连续场景
```
适用：跟随动作、场景扫描

## 输出管理

- **文件命名**: 按[视频创建完整流程](video-creation-workflow.md)的统一规范，如 `分段01.mp4`（Cinematic Drama 为 `节拍01-段1.mp4`）
- **存储位置**: 当前作品的 `temp/<作品名>/` 文件夹
- **格式**: MP4
- **帧率**: 24fps

## 质量检查

1. **动作流畅性**: 确保动作自然流畅
2. **画面稳定性**: 避免过度抖动
3. **与关键帧一致性**: 保持与起始帧的视觉连贯
4. **时长准确性**: 确保时长符合要求

## 常见问题

### 问题 1：动作不自然
- **解决方案**: 使用更具体的动作描述，避免抽象词汇

### 问题 2：画面抖动
- **解决方案**: 添加"稳定镜头"等描述

### 问题 3：与关键帧差异大
- **解决方案**: 在 prompt 中强调"保持与参考图一致的风格"
