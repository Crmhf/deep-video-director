# MIMO TTS 使用指南

## 概述

MIMO TTS 是小米推出的语音合成服务，包含三个模型：

| 模型 | 用途 | 输入 | 输出 |
|------|------|------|------|
| **mimo-v2.5-tts** | 精品音色语音合成 | 文本 | 音频 |
| **mimo-v2.5-tts-voiceclone** | 音色克隆 | 参考音频 + 文本 | 音频 |
| **mimo-v2.5-tts-voicedesign** | 音色设计 | 音色描述 + 文本 | 音频 |

## API 配置

```javascript
{
  baseUrl: 'https://token-plan-cn.xiaomimimo.com',
  apiKey: 'YOUR_API_KEY',
  models: {
    tts: 'mimo-v2.5-tts',
    voiceClone: 'mimo-v2.5-tts-voiceclone',
    voiceDesign: 'mimo-v2.5-tts-voicedesign'
  }
}
```

## 模型 1：mimo-v2.5-tts（精品音色语音合成）

### 特点
- 内置多款高质量精品音色
- 支持风格指令精准遵循
- 支持内联情绪标签逐字控制
- 零提示词捕捉角色气质

### 调用方式

```javascript
const response = await fetch(`${baseUrl}/v1/chat/completions`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${apiKey}`
  },
  body: JSON.stringify({
    model: 'mimo-v2.5-tts',
    messages: [
      {
        role: 'user',
        content: '声音低沉沙哑一点，像个历经沧桑的老前辈在讲述传奇人物。语气里带点由衷的敬佩，娓娓道来。'
      },
      {
        role: 'assistant',
        content: '街口那个老周啊，媳妇走得早，一个人拉扯俩娃，白天蹬三轮，晚上还去夜市摆摊修鞋。'
      }
    ],
    audio: {
      format: 'wav',
      voice: '白桦'  // 可选：冰糖、茉莉、苏打、白桦、Mia、Chloe、Milo、Dean
    }
  })
});
```

### 内置音色

| 音色 | 性别 | 描述 | 适用场景 |
|------|------|------|---------|
| 冰糖 | 女 | 清甜明亮 | 活泼少女、元气角色 |
| 茉莉 | 女 | 温婉柔和 | 温柔知性、邻家姐姐 |
| 苏打 | 女 | 清爽利落 | 职场女性、干练角色 |
| Mia | 女 | 英文女声 | 国际化场景 |
| Chloe | 女 | 英文女声 | 明亮活泼 |
| 白桦 | 男 | 沉稳温厚 | 成熟男性、叙述者 |
| Milo | 男 | 英文男声 | 年轻男性角色 |
| Dean | 男 | 英文男声 | 成熟稳重 |

### 内联情绪标签

支持在文本中嵌入情绪标签：

```javascript
content: '[crying] She\'s gone... she\'s really gone...[pause] but you know what\'s funny? [sniffles] She always said she\'d outlive us all.'
```

支持的标签：
- `[crying]` - 哭泣
- `[pause]` - 停顿
- `[sniffles]` - 抽泣
- `[whispering]` - 耳语
- `[laughing]` - 笑声
- `[sighing]` - 叹气

## 模型 2：mimo-v2.5-tts-voiceclone（音色克隆）

### 特点
- 数秒参考音频即可高保真复刻目标音色
- 无需训练或标注
- 克隆后仍可叠加风格指令与情绪标签
- 支持中英文跨语言克隆

### 调用方式

```javascript
// 读取参考音频文件
const fs = require('fs');
const audioBuffer = fs.readFileSync('voices/温厚沉稳青年男声-v1.wav');
const voiceBase64 = audioBuffer.toString('base64');

const response = await fetch(`${baseUrl}/v1/chat/completions`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${apiKey}`
  },
  body: JSON.stringify({
    model: 'mimo-v2.5-tts-voiceclone',
    messages: [
      {
        role: 'user',
        content: ''  // 可选：风格指令
      },
      {
        role: 'assistant',
        content: '要转换的文本内容'
      }
    ],
    audio: {
      format: 'wav',
      voice: `data:audio/wav;base64,${voiceBase64}`
    }
  })
});
```

### 克隆音色库

项目内置的克隆音色（位于 `voices/` 目录）：

| 音色名称 | 描述 | 适用场景 | 情绪基调 |
|---------|------|---------|---------|
| 温厚沉稳青年男声 | 22岁，中低音域，温厚有力 | 纪录片旁白、知识讲解、故事叙述 | 平静、沉稳、自信、温暖 |
| 冷硬自信青年男声 | 21岁，中低音域，冷硬紧实 | 科技解说、商务介绍、悬疑推理 | 冷酷、自信、压迫、专业 |
| 磁性沧桑中年男声 | 45岁，低音域，沧桑有故事 | 历史故事、人生感悟、情感故事 | 沧桑、深沉、感慨、智慧 |
| 慈祥睿智老年男声 | 65岁，中低音域，温润慈祥 | 哲理故事、人生智慧、传统文化 | 慈祥、睿智、温和、从容 |
| 明亮高亢青年音 | 青年，明亮高亢，富有活力 | 青春故事、活力宣传、运动解说 | 活力、热情、兴奋、阳光 |
| 沉静青年男声 | 青年，沉静克制，平稳内敛 | 文艺作品、内心独白、哲学思考 | 沉静、内敛、克制、深思 |
| 清透克制年轻女声 | 18岁，中高音域，清透偏冷 | 文艺清新、都市故事、独立女性 | 清冷、克制、疏离、平静 |
| 温柔治愈成年女声 | 30岁，中低音域，柔和温暖 | 情感故事、生活日常、治愈系内容 | 温柔、治愈、亲切、关怀 |
| 灵动活泼年轻女声 | 年轻，中高音域，明亮轻盈 | 活泼内容、少女角色、轻松娱乐 | 活泼、灵动、欢快、俏皮 |
| 冷静知性成年女声 | 35岁，中低音域，清晰冷静 | 科技讲解、知识科普、职场内容 | 冷静、知性、专业、理性 |
| 清冷疏离年轻女声 | 25岁，中高音域，清透偏冷 | 高冷角色、神秘氛围、都市情感 | 清冷、疏离、高冷、神秘 |
| 清澈自然少年音 | 16岁，中高音域，清澈干净 | 青春校园、少年角色、成长故事 | 清澈、自然、纯真、真诚 |
| 童真自然女童声 | 10岁，高音域，清脆纯净 | 童话故事、儿童内容、亲子互动 | 童真、天真、活泼、可爱 |

## 模型 3：mimo-v2.5-tts-voicedesign（音色设计）

### 特点
- 无需参考音频，一句话描述即可生成全新音色
- 多维度语义理解：口音、年龄、气质、录音质感
- 支持中英文及多种口音

### 调用方式

```javascript
const response = await fetch(`${baseUrl}/v1/chat/completions`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': `Bearer ${apiKey}`
  },
  body: JSON.stringify({
    model: 'mimo-v2.5-tts-voicedesign',
    messages: [
      {
        role: 'user',
        content: '一位中年男性，说标准普通话，嗓音低沉有磁性，带有轻微的沙哑质感，像纪录片旁白解说员，沉稳而有感染力。'
      },
      {
        role: 'assistant',
        content: '当最后一缕阳光消失在地平线之下，这片沉睡了亿万年的大地开始显露它真正的面貌。'
      }
    ],
    audio: {
      format: 'wav',
      optimize_text_preview: true
    }
  })
});
```

### 音色描述示例

```javascript
// 俄罗斯口音中年男性
content: 'Heavy Russian accent, gruff middle-aged male, blunt and matter-of-fact.'

// ASMR 双耳女声
content: 'Young female, extreme close-up with a binaural, ear-to-ear ASMR feel. Audible breathing, subtle swallowing, and soft natural lip sounds.'

// 纪录片旁白
content: '一位中年男性，说标准普通话，嗓音低沉有磁性，带有轻微的沙哑质感，像纪录片旁白解说员，沉稳而有感染力。'

// 年迈老先生
content: '一位年迈的老先生，说带北方口音的普通话，语速缓慢而沉稳，嗓音略带沙哑和沧桑感，仿佛一位饱经风霜的老爷爷在讲故事。'
```

## 使用建议

### 选择合适的模型

| 场景 | 推荐模型 | 原因 |
|------|---------|------|
| 使用内置音色 | mimo-v2.5-tts | 简单直接，开箱即用 |
| 使用已有音色 | mimo-v2.5-tts-voiceclone | 高保真复刻，保持一致性 |
| 创建全新音色 | mimo-v2.5-tts-voicedesign | 灵活定义，无需参考音频 |

### 音色选择指南

根据内容类型选择音色：

| 内容类型 | 推荐音色 | 原因 |
|---------|---------|------|
| 纪录片旁白 | 温厚沉稳青年男声、磁性沧桑中年男声 | 沉稳有力量感 |
| 知识讲解 | 冷静知性成年女声、温厚沉稳青年男声 | 清晰专业 |
| 情感故事 | 温柔治愈成年女声、磁性沧桑中年男声 | 温暖有共鸣 |
| 活泼内容 | 灵动活泼年轻女声、明亮高亢青年音 | 充满活力 |
| 儿童内容 | 童真自然女童声、清澈自然少年音 | 纯真自然 |
| 悬疑推理 | 冷硬自信青年男声、清冷疏离年轻女声 | 神秘压迫 |
| 科技解说 | 冷静知性成年女声、冷硬自信青年男声 | 专业理性 |

## 常见问题

### Q1: API 返回 "Invalid API Key"
**A**: 确认使用正确的 base URL：`https://token-plan-cn.xiaomimimo.com`

### Q2: TTS 端点返回 404
**A**: TTS 不使用 `/v1/audio/speech` 端点，而是通过 `/v1/chat/completions` 调用

### Q3: 消息格式错误
**A**: TTS 需要 `{"role": "assistant", "content": "要转换的文本"}` 格式

### Q4: 如何使用克隆音色？
**A**: 读取音频文件，转换为 base64，传递给 voice 参数

### Q5: 音色设计描述有什么要求？
**A**: 可以从年龄、性别、口音、音色、语速、气质、录音质感等维度自由描述
