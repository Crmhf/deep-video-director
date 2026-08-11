# API 使用指南

## 概述

本文档记录了视频构建过程中各个 API 的**实测调用记录**（含曾经踩过的坑），供溯源与排查。

> **正式执行以各自权威文档为准**：douzimi 关键帧与分段视频 → [douzimi 执行 API 参考](../../tools/douzimi-api.md)；MIMO TTS → [mimo-tts-guide.md](mimo-tts-guide.md)；MiniMax 音乐 → [背景音乐生成指南](background-music-guide.md)。本文件第 4 节"MIMO TTS（待修复）"记录的是旧问题，正确端点与调用方式已由 mimo-tts-guide.md 解决；macOS `say` 仅作无密钥时的临时兜底，不作为正式路径。

## 1. douzimi 图片生成 API

### 端点
```
POST http://cf.douzimi.com:58728/v1/images/generations
```

### 请求格式
```json
{
  "model": "qwen-image-flash",
  "prompt": "图片描述",
  "n": 1,
  "size": "576x1024"
}
```

### 响应格式
返回 base64 编码的图片数据：
```json
{
  "data": [
    {
      "b64_json": "base64编码的图片数据",
      "url": null
    }
  ]
}
```

### 示例代码
```javascript
const response = await fetch('http://cf.douzimi.com:58728/v1/images/generations', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer YOUR_API_KEY'
  },
  body: JSON.stringify({
    model: 'qwen-image-flash',
    prompt: '卡通动画风格，程序员坐在电脑前',
    n: 1,
    size: '576x1024'
  })
});
```

## 2. douzimi 视频生成 API

### 端点
```
POST http://cf.douzimi.com:58728/v1/video/generations
```

### 请求格式（重要：必须使用 multipart/form-data）
```
Content-Type: multipart/form-data
```

### 参数
- `model`: 模型名称，如 `wan2.2-ti2v-5b`
- `prompt`: 视频描述文本
- `duration`: 视频时长（秒）

### 响应格式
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

### 示例代码
```javascript
const formData = new FormData();
formData.append('model', 'wan2.2-ti2v-5b');
formData.append('prompt', '程序员疲惫地敲击键盘');
formData.append('duration', '3');

const response = await fetch('http://cf.douzimi.com:58728/v1/video/generations', {
  method: 'POST',
  headers: {
    'Authorization': 'Bearer YOUR_API_KEY'
  },
  body: formData
});
```

### 注意事项
- **不能使用 JSON 格式**，必须使用 multipart/form-data
- 返回的是任务 ID，需要轮询查询任务状态
- 视频生成是异步的，需要等待完成

## 3. MiniMax 音乐生成 API

### 端点
```
POST https://api.minimaxi.com/v1/music_generation
```

### 请求格式
```json
{
  "model": "music-2.6",
  "lyrics": "[纯音乐]",
  "prompt": "古风国乐，悠扬典雅，纯音乐，无人声"
}
```

### 参数说明
- `model`: 模型名称，如 `music-2.6`
- `lyrics`: 歌词内容，纯音乐时使用 `"[纯音乐]"`
- `prompt`: 音乐风格描述

### 响应格式
返回 base64 编码的音频数据：
```json
{
  "data": {
    "audio": "base64编码的音频数据"
  }
}
```

### 示例代码
```javascript
const response = await fetch('https://api.minimaxi.com/v1/music_generation', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer YOUR_API_KEY'
  },
  body: JSON.stringify({
    model: 'music-2.6',
    lyrics: '[纯音乐]',
    prompt: '古风国乐，悠扬典雅，纯音乐，无人声'
  })
});
```

### 纯音乐生成
要生成纯音乐（无人声），使用以下配置：
```json
{
  "lyrics": "[纯音乐]",
  "prompt": "音乐风格描述，纯音乐，无人声"
}
```

## 4. MIMO TTS API（待修复）

### 问题
当前 API Key 返回 "Invalid API Key" 错误。

### 可能的端点
- `https://api.xiaomimimo.com/v1/audio/speech` (404)
- `https://api.xiaomimimo.com/v1/chat/completions` (Invalid API Key)

### 需要确认
1. API Key 是否正确
2. 正确的端点格式
3. 请求参数格式

### 临时解决方案
使用 macOS `say` 命令生成语音：
```bash
say -o output.aiff "要转换的文本"
```

## 5. 任务状态查询

对于异步 API（如视频生成），需要轮询查询任务状态：

```javascript
async function pollTaskStatus(taskId) {
  const response = await fetch(`http://cf.douzimi.com:58728/v1/tasks/${taskId}`, {
    headers: {
      'Authorization': 'Bearer YOUR_API_KEY'
    }
  });
  return await response.json();
}
```

## 常见问题

### Q1: douzimi 视频 API 返回 "prompt is required"
**A**: 必须使用 `multipart/form-data` 格式，不能使用 JSON。

### Q2: MiniMax 音乐 API 返回 "lyrics is required"
**A**: 必须提供 `lyrics` 参数，纯音乐时使用 `"[纯音乐]"`。

### Q3: MIMO TTS API 返回 "Invalid API Key"
**A**: 需要确认 API Key 是否正确，或者尝试其他端点。

### Q4: 图片生成返回 base64 而不是 URL
**A**: 这是正常的，需要将 base64 解码后保存为文件。
