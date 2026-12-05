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

MIMO TTS 没有独立的语速/音量数值参数，**语速与情感通过风格指令文字和内联情绪标签控制**（见下方"语速与情感"），旁白文本只放 `assistant` 内容中。

## API 调用

MIMO TTS 的**真实调用方式以 [mimo-tts-guide.md](mimo-tts-guide.md) 为准**：通过 `POST {baseUrl}/v1/chat/completions` 调用，`messages` 中 `user` 放风格指令（含语速、情感、音色气质描述）、`assistant` 放要合成的文本，`audio.voice` 指定音色（内置音色用名字如"白桦"，克隆音色用 `data:audio/wav;base64,...`）。本指南不再重复示例代码，避免与权威文档口径不一致；调用前完整读取 mimo-tts-guide.md 和 [config/models.js](../config/models.js)。

### TTS 降级（效果无法确定时）

mimo TTS 连续重试仍无法确定效果（语速、咬字、情感始终不达标）或服务不可用时，可用 **MiniMax 同步语音合成**兜底：

- 配置见 `config/models.js` 的 `speech` 段：`POST {speech.baseUrl}/t2a_v2`，模型 `speech-2.8-hd`（情绪渲染）或 `speech-2.8-turbo`（更快），单次 ≤10,000 字符。
- 实测约束：`audio_setting.sample_rate` 只接受 `32000`；`output_format: "hex"` 时 `data.audio` 按十六进制解码落盘。
- 完整请求示例与坑位见 [api-usage-guide.md](api-usage-guide.md) 的“降级：MiniMax 同步语音合成”。
- 降级后仍须走同一套质量检查（发音、情感、语速、音量），并在交付说明中记录实际使用的模型。

## 语速与情感

MIMO TTS 支持**内联情绪标签**（见 mimo-tts-guide.md），直接在旁白文本中标记情绪与停顿：

| 标签 | 效果 | 示例 |
|------|------|------|
| `[crying]` | 哭泣 | `[crying] 她真的离开了…` |
| `[pause]` | 停顿 | `但你知道吗？[pause] 她总说要活得比我们都久` |
| `[whispering]` | 耳语 | `[whispering] 别出声，有人在听` |
| `[laughing]` | 笑声 | `[laughing] 这也太荒谬了` |
| `[sighing]` | 叹气 | `[sighing] 算了，就这样吧` |
| `[sniffles]` | 抽泣 | `[sniffles] 我没事，真的` |

语速、音调和整体气质通过 `user` 风格指令自然语言描述控制（例如"声音低沉沙哑一点，语速偏慢，像在讲述一段回忆"），**不使用数值参数**；风格指令只影响表达方式，不改变 `assistant` 中的旁白文本。

## 输出管理

- **文件命名**: 按[视频创建完整流程](video-creation-workflow.md)的统一规范，如 `分段01-旁白.wav`（Cinematic Drama 角色对白为 `节拍01-段1-<角色>.wav`）
- **存储位置**: 当前作品的 `<作品名>/temp/audio/` 文件夹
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
