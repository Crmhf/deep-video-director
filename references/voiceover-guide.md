# 旁白生成指南

## 概述

旁白是视频的灵魂，能够引导观众理解内容、传递情感。使用 MIMO TTS 服务生成高质量的旁白音频。

> **本指南与音色参考指南的分工**：本指南（`voiceover-guide.md`）只负责"如何调用 mimo 生成旁白音频"的执行层；音色路线选择（已有／新建／候选）、片段 1 确认、统一音色锚点与音色资产版本管理，以 [音色参考与音频转换指南](voice-reference-guide.md) 为准。内置音色的唯一权威清单见 [内置音色库](reference-asset-library.md)，本指南不再重复音色表。

## 模型配置

- **模型服务**: mimo
- **API 端点**: 以 [config/models.js](../config/models.js) 的 `mimo.baseUrl` 为准（示例代码均用变量拼接，不硬编码域名）
- **模型**: 
  - `mimo-v2.5-tts` - 标准语音合成
  - `mimo-v2.5-tts-voiceclone` - 声音克隆
  - `mimo-v2.5-tts-voicedesign` - 声音设计

## 音色选择

选择音色前完整读取[内置音色库](reference-asset-library.md)展示清单，或按[音色参考与音频转换指南](voice-reference-guide.md)的路线新建音色；用户未作选择时停止在生成前，不代替用户决定。

## 旁白编写原则

### 1. 语言风格

- **口语化**: 避免书面语，使用自然的口语表达
- **简洁明了**: 每句话表达一个完整意思
- **节奏感**: 注意句子的长短搭配

### 2. 分段原则

- **每段 2-5 秒**: 配合视频分段
- **语义完整**: 每段旁白表达完整意思
- **情感递进**: 注意情感的自然过渡

### 3. Prompt 结构

```
[情感基调]，[语速]，[音量]，[旁白文本]
```

## API 调用

### 标准 TTS

```javascript
const config = require('./config/models.js');

async function generateVoiceover(text, voice, outputPath) {
  const response = await fetch(`${config.mimo.baseUrl}/audio/speech`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.mimo.apiKey}`
    },
    body: JSON.stringify({
      model: config.mimo.models.tts,
      input: text,
      voice: voice,
      speed: 1.0,
      response_format: 'wav'
    })
  });
  
  const audioBuffer = await response.arrayBuffer();
  // 保存音频文件
  return outputPath;
}
```

### 声音克隆

```javascript
async function cloneVoice(text, referenceAudioPath, outputPath) {
  const referenceBuffer = fs.readFileSync(referenceAudioPath);
  const base64Reference = referenceBuffer.toString('base64');
  
  const response = await fetch(`${config.mimo.baseUrl}/audio/speech`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.mimo.apiKey}`
    },
    body: JSON.stringify({
      model: config.mimo.models.voiceClone,
      input: text,
      reference_audio: base64Reference,
      speed: 1.0,
      response_format: 'wav'
    })
  });
  
  const audioBuffer = await response.arrayBuffer();
  return outputPath;
}
```

## 语速控制

| 语速 | 值 | 适用场景 |
|------|------|---------|
| 慢速 | 0.8 | 抒情、强调 |
| 正常 | 1.0 | 标准叙事 |
| 快速 | 1.2 | 活泼、紧凑 |

## 情感表达

### 情感类型

- **平静**: 标准语速，平稳音调
- **激动**: 稍快语速，音调起伏
- **悲伤**: 慢速，低沉音调
- **欢快**: 快速，明亮音调
- **紧张**: 快速，音调紧绷

### 情感 Prompt 示例

```
平静叙述，语速适中，音调平稳，今天是个阳光明媚的日子
```

```
激动兴奋，语速稍快，音调上扬，我们终于成功了
```

## 输出管理

- **文件命名**: `旁白_01.wav`, `旁白_02.wav`, ...
- **存储位置**: `temp/` 目录
- **格式**: WAV (48kHz, 16-bit, 双声道)

## 质量检查

1. **发音准确**: 确保发音清晰准确
2. **情感适当**: 情感表达与内容匹配
3. **语速合适**: 语速与视频节奏匹配
4. **音量一致**: 各段音量保持一致

## 常见问题

### 问题 1：发音不准确
- **解决方案**: 使用拼音标注，或调整文本

### 问题 2：情感不自然
- **解决方案**: 调整情感描述，或选择更合适的音色

### 问题 3：音量不一致
- **解决方案**: 后期使用音频处理软件调整
