# 背景旁白生成指南

## 概述

旁白是视频的灵魂，能够引导观众理解内容、传递情感。使用 MIMO TTS 服务生成高质量的旁白音频。

## 模型配置

- **模型服务**: mimo
- **API 端点**: `https://api.xiaomimimo.com/v1`
- **模型**: 
  - `mimo-v2.5-tts` - 标准语音合成
  - `mimo-v2.5-tts-voiceclone` - 声音克隆
  - `mimo-v2.5-tts-voicedesign` - 声音设计

## 音色选择

### 内置音色库

#### 男声

| 音色 | 描述 | 适用场景 |
|------|------|---------|
| 温厚沉稳青年男声 | 22岁左右，中低音域，温厚有力 | 纪录片、解说 |
| 冷硬自信青年男声 | 21岁左右，中低音域，冷硬紧实 | 科技解说、商务 |
| 磁性沧桑中年男声 | 45岁左右，低音域，沧桑有故事 | 历史、情感故事 |
| 慈祥睿智老年男声 | 65岁左右，中低音域，温润慈祥 | 哲理、人生感悟 |
| 明亮高亢青年音 | 青年男声，明亮有活力 | 活力宣传、青春故事 |
| 沉静青年男声 | 青年男声，沉静克制 | 文艺、内省 |

#### 女声

| 音色 | 描述 | 适用场景 |
|------|------|---------|
| 清透克制年轻女声 | 18岁左右，中高音域，清透偏冷 | 文艺、清新 |
| 温柔治愈成年女声 | 30岁左右，中低音域，温暖亲切 | 生活、情感 |
| 灵动活泼年轻女声 | 年轻女声，明亮轻盈 | 活泼、青春 |
| 冷静知性成年女声 | 35岁左右，中低音域，清晰冷静 | 科技、知识 |
| 清冷疏离年轻女声 | 25岁左右，中高音域，疏离克制 | 高冷、神秘 |

#### 童声

| 音色 | 描述 | 适用场景 |
|------|------|---------|
| 童真自然女童声 | 10岁左右，高音域，清脆纯净 | 童话、儿童内容 |
| 清澈自然少年音 | 16岁左右，中高音域，清澈干净 | 青春、校园 |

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
