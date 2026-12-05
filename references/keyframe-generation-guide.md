# 关键帧图片生成指南

## 概述

关键帧是视频中每个分段的起始画面，用于引导后续视频生成。使用图片生成模型创建高质量的关键帧，确保视频片段之间的视觉连贯性。

## 模型配置

- **模型服务**: MiniMax 图片服务（`config.image`）
- **API 端点**: `https://api.minimax.cn/v1`（以 `config.image.baseUrl` 为准）
- **文生图模型**: `MiniMax-H3-Image`（以 `config.image.models.generate` 为准；高速版为 `MiniMax-H3-Image-Highspeed`）
- **图片编辑模型**: `MiniMax-H3-Image`（以 `config.image.models.edit` 为准）
- **输出格式**: 图片 URL（必须立即下载落盘）

## 输入规范

### Prompt 编写原则

1. **详细描述画面内容**：主体人物/物体、场景环境、动作姿态、光线氛围、色彩基调。
2. **保持视觉一致性**：全片使用统一的 style 描述；人物特征描述一致；色彩和光影风格统一。
3. **Prompt 结构**：
   ```
   [风格描述]，[主体描述]，[场景环境]，[动作姿态]，[光线氛围]，[细节特征]，纯画面无边框
   ```
   比例不写入 Prompt 文字，只通过 API 的 `size` 参数控制（见下方“比例与画幅”）。

### 示例 Prompt

```
卡通动画风格，一位年轻的程序员坐在电脑前，古风书房环境，木桌竹椅，屏幕发出蓝光，窗外明月高悬，温馨的暖色灯光，纯画面无边框
```

## 比例与画幅（正式规则）

比例在视频创建时确定（见 [视频创建完整流程](video-creation-workflow.md) 第一步），关键帧生成只通过 API 的 `size` 参数映射该比例，**禁止在 prompt 文字中出现“9:16 竖屏”“16:9 横屏”等比例描述**——这类文字会诱导模型生成带手机边框、设备外壳或屏幕截图样式的图片。

### 比例与 size 映射

| 比例 | size | 适用平台 |
| --- | --- | --- |
| 9:16 | 720x1280 | 抖音、快手、TikTok |
| 16:9 | 1280x720 | YouTube、B站 |
| 4:3 | 1024x768 | 传统视频 |
| 3:4 | 768x1024 | 小红书 |
| 1:1 | 1024x1024 | Instagram |

映射值同时写在 `config.video.ratios[ratio].size`，全片关键帧统一使用同一 `size`。

### size 的硬性限制（实测）

- `size` 面积必须在 **655,360 ~ 20,000,000 像素**之间。旧值 `576x1024`（589,824）会被拒绝：`area must be between 655360 and 20000000`。
- **只用 `size` 控制画幅**：`width`/`height` 与 `aspect_ratio` 实测都不精确（分别返回 4736x3552、3072x5472），不要使用。

### 避免手机边框和设备外壳

1. **通过 `size` 参数控制比例**，不在 prompt 中写任何比例词。
2. **在提示词中明确说明不要边框**：“纯画面，无边框，无设备外壳”“直接画面，无手机框”“纯内容画面，无UI元素”。
3. **正确的提示词格式**：`[风格描述]，[主体描述]，[场景环境]，[动作姿态]，纯画面无边框`。

### 示例对比

**❌ 错误示例**：
```
9:16 竖屏，卡通动画风格，一位年轻程序员坐在电脑前
```

**✅ 正确示例**：
```
卡通动画风格，一位年轻程序员坐在电脑前，现代办公室环境，纯画面无边框
```

## API 调用（文生图）

```javascript
const config = require('./config/models.js');

async function generateKeyframe(prompt, outputPath) {
  const response = await fetch(`${config.image.baseUrl}/images/generations`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.image.apiKey}`
    },
    body: JSON.stringify({
      model: config.image.models.generate,
      prompt: prompt,
      n: 1,
      size: '720x1280'  // 由创建视频时确定的比例映射而来
    })
  });

  const data = await response.json();
  // 图片接口返回 URL（不是 base64），必须立即下载落盘
  const url = data.data[0].url;
  const img = await fetch(url);
  fs.writeFileSync(outputPath, Buffer.from(await img.arrayBuffer()));
  return outputPath;
}
```

完整请求／响应、错误处理与下载规范见 [执行 API 参考](../tools/douzimi-api.md)。

## 人物参考图接入（保持人物一致性的关键环节）

有关键人物时，关键帧生成必须连接已确认的人物参考图（图生图），不要只靠文字转述特征。人物清单与参考图的规划完整遵循 [人物参考图指南](character-reference-image-guide.md)。

### 规则

1. **人物清单与参考图未确认前，不生成关键帧。** 旁白定稿后先建立“人物—身份职责—辨识特征—出现片段”对应表，关键人物逐一生成独立参考图并交用户确认。
2. 每个关键帧只连接本片段实际出现、需要稳定身份的关键人物参考图；编号按当前节点的真实连接顺序，不沿用其他片段的旧编号。
3. **参考图只负责人物身份**（相貌、比例、服装、材质）；关键帧的场景、光线、构图按片段需求在 prompt 中重新描述，不复制参考图背景。
4. 无固定形象的群演不连接参考图。Prompt 说明群演与关键人物使用同一视觉媒介、造型语言和渲染体系，但不复制关键人物的具体脸、发型和服装。

### Prompt 指代写法

有关键人物时，在关键帧 prompt 开头逐张定义：

```
参考图1为人物甲的人物参考图。将参考图1中具有{2-3个稳定静态特征}的人物定义为“人物甲”。关键帧中的人物甲参考图1的人物形象。
```

多个关键人物时按连接顺序逐张编号定义；同一人物在全部关键帧中使用同一标签与同一组稳定特征，确保跨关键帧形象一致。

### API 调用示例（图生图，multipart）

```javascript
const config = require('./config/models.js');

async function generateKeyframeWithRefs(prompt, refImagePaths, outputPath, size) {
  const formData = new FormData();
  formData.append('model', config.image.models.edit);
  formData.append('prompt', prompt);
  formData.append('size', size);          // 与文生图同一取值
  refImagePaths.forEach((p) => {
    formData.append('image', new Blob([fs.readFileSync(p)]), path.basename(p));  // 1~16 张，重复同名字段
  });

  const response = await fetch(`${config.image.baseUrl}/images/edits`, {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${config.image.apiKey}` },  // 不手动设 Content-Type
    body: formData
  });

  const data = await response.json();
  const url = data.data[0].url;
  const img = await fetch(url);
  fs.writeFileSync(outputPath, Buffer.from(await img.arrayBuffer()));
  return outputPath;
}
```

实测：单张与多张参考图（重复 `image` 字段或使用 `image[]`）均返回 200，且 `size` 生效。响应与文生图一致（`data[0].url`），同样必须立即下载。

### 无参考图时的兜底

只有该片段完全没有需要稳定身份的关键人物时，才允许纯文生图；此时特征描述取自人物清单的“辨识特征”列，并在全部关键帧中保持一致。

## 输出管理

- **文件命名**: 按[视频创建完整流程](video-creation-workflow.md)的统一规范，如 `分段01-关键帧.png`（Cinematic Drama 为 `节拍01-段1-关键帧.png`）
- **存储位置**: 当前作品的 `<作品名>/temp/images/` 文件夹
- **下载**: 接口返回的是 URL，生成后立即下载并确认文件大小大于 0，不要只记录链接

## 质量检查

1. **视觉清晰度**: 主体清晰可辨
2. **风格一致性**: 与全片 style 保持一致
3. **人物一致性**: 关键帧人物与已确认人物参考图一致；同一人物在所有关键帧中使用同一标签与同一组稳定特征
4. **构图合理性**: 符合视频构图需求
5. **色彩协调**: 色彩搭配和谐
6. **尺寸正确**: 实际输出尺寸等于请求的 `size`

## 常见问题

### 问题 1：人物特征不稳定
**解决方案**: 首选连接已确认的人物参考图走 `/images/edits`；其次使用更详细的特征描述并保持全片一致。

### 问题 2：风格不一致
**解决方案**: 在每个 prompt 中添加统一的 style 描述，全片使用同一组色彩和光影描述。

### 问题 3：构图不符合预期
**解决方案**: 明确描述画面构图，如“居中构图”“三分法构图”。

### 问题 4：出现手机边框或设备外壳
**解决方案**: 不在提示词中写比例描述；通过 `size` 控制比例；在提示词末尾添加“纯画面，无边框，无设备外壳”。

### 问题 5：报 `area must be between 655360 and 20000000`
**解决方案**: `size` 面积过小或过大，改用上表映射值。

### 问题 6：报 `unknown model "..."`
**解决方案**: 模型名不在该服务支持列表内，核对 `config.image.models`（MiniMax 图片服务只接受 `MiniMax-H3-Image` 与 `MiniMax-H3-Image-Highspeed`）。
