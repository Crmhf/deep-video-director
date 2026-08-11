# 关键帧图片生成指南

## 概述

关键帧是视频中每个分段的起始画面，用于引导后续视频生成。使用图片生成模型创建高质量的关键帧，确保视频片段之间的视觉连贯性。

## 模型配置

- **模型服务**: douzimi
- **API 端点**: `http://cf.douzimi.com:58728/v1`
- **模型名称**: `qwen-image-flash`
- **输出格式**: PNG

## 输入规范

### Prompt 编写原则

1. **详细描述画面内容**：
   - 主体人物/物体
   - 场景环境
   - 动作姿态
   - 光线氛围
   - 色彩基调

2. **保持视觉一致性**：
   - 全片使用统一的 style 描述
   - 人物特征描述一致
   - 色彩和光影风格统一

3. **Prompt 结构**：
   ```
   [画面比例] [风格描述]，[主体描述]，[场景环境]，[动作姿态]，[光线氛围]，[细节特征]
   ```

### 示例 Prompt

```
9:16 竖屏，卡通动画风格，一位年轻的程序员坐在电脑前，古风书房环境，木桌竹椅，屏幕发出蓝光，窗外明月高悬，温馨的暖色灯光
```

## API 调用

```javascript
const config = require('./config/models.js');

async function generateKeyframe(prompt, outputPath) {
  const response = await fetch(`${config.douzimi.baseUrl}/images/generations`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.douzimi.apiKey}`
    },
    body: JSON.stringify({
      model: config.douzimi.models.image,
      prompt: prompt,
      n: 1,
      size: '1024x1024'  // 根据比例调整
    })
  });
  
  const data = await response.json();
  // 下载并保存图片
  return data.data[0].url;
}
```

## 输出管理

- **文件命名**: `关键帧_01.png`, `关键帧_02.png`, ...
- **存储位置**: `temp/` 目录
- **分辨率**: 根据视频比例自动选择

## 质量检查

1. **视觉清晰度**: 确保主体清晰可辨
2. **风格一致性**: 与全片 style 保持一致
3. **构图合理性**: 符合视频构图需求
4. **色彩协调**: 色彩搭配和谐

## 常见问题

### 问题 1：人物特征不稳定
- **解决方案**: 使用更详细的特征描述，添加参考图

### 问题 2：风格不一致
- **解决方案**: 在每个 prompt 中添加统一的 style 描述

### 问题 3：构图不符合预期
- **解决方案**: 明确描述画面构图，如"居中构图"、"三分法构图"
