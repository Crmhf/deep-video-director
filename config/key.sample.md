# API Key 模板（复制成 ak/key.md 后填写真实值）

## 用法

```bash
mkdir -p ak
cp config/key.sample.md ak/key.md
vim ak/key.md
```

`ak/` 目录已被 `.gitignore` 排除，`ak/key.md` 里的真实密钥不会进入版本库。`config/models.js`（由 `config/models.sample.js` 复制而来）在启动时读取本文件，自身不含凭据。

## 读取格式

解析器只认下面这种行，其余内容（说明、表格、注释）随意写：

```
- <配置段>.<字段>: <值>
```

字段名对应 `config/models.js` 的配置段：`douzimi` / `image` / `speech` / `mimo` / `videoLocal`。

## 各服务该填什么

| 服务 | 配置段 | 用途 |
| --- | --- | --- |
| douzimi 统一网关 | `douzimi.apiKey` | 文本创作、视觉理解 |
| MiniMax | `image.apiKey` | 关键帧文生图、图片编辑 |
| MiniMax | `speech.apiKey` | 语音合成 / 语音转文字降级路径（与 `image.apiKey` 同一把） |
| mimo | `mimo.apiKey` | 旁白 TTS（正式路径）、音色克隆、音色设计、ASR |
| 本地视频服务 | `videoLocal.apiKey` | 服务未启用鉴权，留空 |

## 填写区

<!-- 下面这些行会被 config/models.js 解析，格式不要改；换 key 只改这里 -->

- douzimi.apiKey: 填入你的网关 key
- image.apiKey: 填入你的 MiniMax key
- speech.apiKey: 填入你的 MiniMax key（通常与 image 相同）
- mimo.apiKey: 填入你的 mimo key
