# 视频创建完整流程指南

## 概述

本文档是 deep-video-director 的关键帧驱动制作流程（当前唯一主流程）：从零开始创建一个完整视频的六个步骤，涵盖从主题规划到最终输出的全流程。视频生成通过 douzimi 关键帧（qwen-image-flash）＋ 图生视频（wan2.2-ti2v-5b）完成，不再单独使用 Seedance 参考图直连流程。

## 流程总览

```
1. 创建视频 → 2. 整理分镜脚本 → 3. 生成关键帧 → 4. 生成分段视频 → 5. 生成音频 → 6. 合并输出
```

## 第一步：创建视频 - 需求收集

### 1.1 视频主题

确定视频的核心主题和内容方向：

- **主题类型**: 故事类、教程类、宣传类、纪录类等
- **内容方向**: 具体要讲述什么内容
- **目标受众**: 面向谁制作

### 1.2 视频风格

选择视觉风格（参考 `modes/` 目录）：

- **Animated Explainer**: 动画解说风格
- **Cinematic Drama**: 电影剧情风格
- **Storytime Animation**: 故事动画风格

### 1.3 视频比例

根据发布平台选择合适的比例：

| 比例 | 尺寸 | 适用平台 |
|------|------|---------|
| 9:16 | 576x1024 | 抖音、快手、TikTok |
| 16:9 | 1024x576 | YouTube、B站 |
| 4:3 | 768x576 | 传统视频 |
| 3:4 | 576x768 | 小红书 |
| 1:1 | 576x576 | Instagram |

> 比例一旦确定，后续所有关键帧的 `size` 参数与分段视频节点全部继承此值，不再重复选择。关键帧 prompt 中不出现任何比例词（会诱发手机边框），比例只通过 API `size` 参数传递，映射见 [关键帧生成指南](keyframe-generation-guide.md)。

### 1.4 视频时长

确定总时长和分段策略：

- **短视频**: 15-30秒 (5-10个分段)
- **中视频**: 1-3分钟 (20-60个分段)
- **长视频**: 3-5分钟 (60-100个分段)

> 分段是唯一生成单位：一个分段 = 一个旁白子句 + 一个关键帧 + 一个图生视频请求 + 一段旁白音频，编号一一对应。旁白子句长度按分段时长档位控制（中文 2 秒约 8–12 字、3 秒约 12–15 字、5 秒约 20–25 字），见主 `SKILL.md` 共享片段规则。

### 1.5 字幕设置

字幕分为两种类型，详见 [字幕设计指南](subtitle-design-guide.md)：

**字幕类型**：
- **旁白字幕**: 对应旁白语音，用于第三人称叙述
- **角色字幕**: 对应角色对话，用于第一人称或直接引语

**字幕配置**：
- **是否需要字幕**: 是/否
- **字幕位置**: 底部/顶部/居中
- **字幕样式**: 默认/高亮/自定义
- **字幕背景**: 透明/半透明/纯色

**音色配置**：
- **旁白音色**: 参考内置音色库，用于旁白字幕
- **角色音色**: 为每个主要角色分配独立音色，用于角色字幕
- **语速**: 慢速/正常/快速
- **情感基调**: 平静/激动/悲伤/欢快

### 1.7 背景音乐

- **是否需要背景音乐**: 是/否
- **音乐类型**: 温馨/紧张/激昂/悲伤
- **音乐风格**: 古风/现代/电子/自然

## 第二步：整理分镜脚本

### 2.1 分镜结构

每个分段包含：

```markdown
## 第 N 段（起始秒-结束秒）

**配图关键词**: [风格描述]，[主体描述]，[场景环境]，[动作姿态]，纯画面无边框

**画面**: 详细的画面描述，包括：
- 主体动作
- 场景变化
- 镜头运动
- 氛围营造

**字幕**: 
- 类型: 旁白 / 角色
- 角色: [角色名称]（仅角色字幕需要）
- 内容: 字幕文本
- 音色: [音色名称]（仅角色字幕需要）
```

### 2.2 分镜示例

#### 示例 1：旁白字幕

```markdown
## 第 1 段（0-3秒）

**配图关键词**: 卡通动画风格，白色圆身人物，一位年轻程序员坐在电脑前，古风书房环境，纯画面无边框

**画面**: 镜头从窗外缓缓推进，程序员专注地敲击键盘，屏幕代码滚动，窗外明月高悬

**字幕**: 
- 类型: 旁白
- 内容: 深夜十一点，程序员小王还在加班
```

#### 示例 2：角色字幕

```markdown
## 第 5 段（14-18秒）

**配图关键词**: 卡通动画风格，白色圆身人物，程序员穿着古代衣服照镜子，惊讶表情，纯画面无边框

**画面**: 程序员走到铜镜前，发现自己穿着古装，一脸震惊

**字幕**: 
- 类型: 角色
- 角色: 程序员
- 内容: 我...我这是穿越了？
- 音色: 温厚沉稳青年男声
```

**旁白**: 在这个数字时代，有这样一位程序员...

**字幕**: 在这个数字时代
```

### 2.3 分镜编写原则

1. **每段 2-5 秒**: 配合视频生成模型的最佳时长
2. **语义完整**: 每段表达一个完整的意思
3. **动作明确**: 使用可观察的动词描述动作
4. **镜头清晰**: 明确镜头运动方式

## 第三步：生成关键帧图片

### 3.1 准备工作

- 读取分镜脚本中的"配图关键词"
- **先完成人物规划**：按 [人物参考图指南](character-reference-image-guide.md) 建立全片人物清单，为每个关键人物生成独立参考图并交用户确认；人物清单未确认前不生成关键帧
- 确保所有分镜的风格描述一致
- 从第一步确定的视频比例映射出统一 `size` 参数（9:16 → 576x1024，映射见 [关键帧生成指南](keyframe-generation-guide.md)）

### 3.2 生成流程

```javascript
// 读取分镜脚本
const storyboard = readStoryboard('分镜脚本.md');

// 遍历每个分段
for (const segment of storyboard) {
  // 生成关键帧图片（比例通过 size 参数传递，prompt 中不写比例词）
  const keyframe = await generateKeyframe({
    prompt: segment.imageKeyword,
    refImage: segment.refImages, // 本片段需要的关键人物参考图（无关键人物时省略）
    size: videoSizes[videoRatio], // 如 '9:16' → '576x1024'
    outputPath: `temp/关键帧_${segment.number}.png`
  });
}
```

### 3.3 质量检查

- 确保图片清晰
- 风格一致
- 人物与已确认参考图一致（同一人物跨关键帧使用同一标签与稳定特征）
- 构图合理

## 第四步：生成分段视频

### 4.1 准备工作

- 关键帧图片已生成
- 准备运动描述

### 4.2 生成流程

```javascript
// 遍历每个分段
for (const segment of storyboard) {
  // 读取关键帧图片
  const keyframePath = `temp/关键帧_${segment.number}.png`;
  
  // 生成分段视频
  const video = await generateSegmentVideo({
    image: keyframePath,
    prompt: segment.motionDescription,
    duration: segment.duration,
    outputPath: `temp/片段_${segment.number}.mp4`
  });
}
```

### 4.3 运镜描述

- **固定镜头**: 主体保持静止
- **推镜头**: 聚焦主体细节
- **拉镜头**: 展现全貌
- **平移镜头**: 跟随动作

## 第五步：生成音频

### 5.1 生成旁白

```javascript
// 遍历每个分段
for (const segment of storyboard) {
  // 生成旁白音频
  const voiceover = await generateVoiceover({
    text: segment.voiceover,
    voice: selectedVoice,
    speed: voiceSpeed,
    outputPath: `temp/旁白_${segment.number}.wav`
  });
}
```

### 5.2 生成背景音乐

```javascript
// 生成背景音乐
const music = await generateBackgroundMusic({
  prompt: musicDescription,
  duration: totalDuration,
  outputPath: 'temp/背景音乐.mp3'
});
```

### 5.3 音频混合

- 旁白音量: 100%
- 背景音乐音量: 20%
- 确保旁白清晰可闻

## 第六步：合并输出

### 6.1 合并流程

```bash
# 1. 合并分段视频
ffmpeg -f concat -safe 0 -i filelist.txt -c copy temp/merged_video.mp4

# 2. 合并旁白音频
ffmpeg -i "concat:旁白_01.wav|旁白_02.wav|..." -c copy temp/merged_voiceover.wav

# 3. 混合背景音乐和旁白
ffmpeg -i merged_voiceover.wav -i 背景音乐.mp3 \
  -filter_complex "[0:a]volume=1.0[voice];[1:a]volume=0.2[music];[voice][music]amix=inputs=2:duration=longest[out]" \
  -map "[out]" temp/mixed_audio.wav

# 4. 添加字幕
ffmpeg -i merged_video.mp4 -vf "subtitles=字幕.srt" -c:a copy temp/video_with_subs.mp4

# 5. 最终合并
ffmpeg -i video_with_subs.mp4 -i mixed_audio.wav \
  -c:v copy -c:a aac -b:a 192k \
  -map 0:v:0 -map 1:a:0 \
  output/final_video.mp4
```

### 6.2 输出规格

- **格式**: MP4
- **视频编码**: H.264
- **音频编码**: AAC
- **比特率**: 视频 2-5Mbps，音频 128-192kbps

## 质量检查清单

### 视觉质量
- [ ] 画面清晰，无模糊
- [ ] 风格一致，无漂移
- [ ] 人物特征稳定
- [ ] 色彩协调

### 音频质量
- [ ] 旁白清晰可闻
- [ ] 背景音乐音量适当
- [ ] 音视频同步
- [ ] 无杂音、爆音

### 内容质量
- [ ] 故事连贯
- [ ] 节奏适当
- [ ] 情感表达准确
- [ ] 字幕准确

## 常见问题

### Q1: 人物特征不稳定
**解决方案**: 
- 使用更详细的特征描述
- 添加人物参考图
- 保持描述一致

### Q2: 风格漂移
**解决方案**:
- 在每个 prompt 中添加统一的 style 描述
- 使用固定的色彩和光影描述

### Q3: 音视频不同步
**解决方案**:
- 确保所有片段帧率一致
- 调整音频时长匹配视频

### Q4: 文件过大
**解决方案**:
- 调整视频比特率
- 使用更高效的编码器
- 降低分辨率

## 工具和资源

### 模型服务

| 用途 | 服务 | 模型 |
|------|------|------|
| 图片生成 | douzimi | qwen-image-flash |
| 视频生成 | douzimi | wan2.2-ti2v-5b |
| 语音合成 | mimo | mimo-v2.5-tts |
| 音乐生成 | minimax | music-2.6 |

### 参考文档

- [关键帧生成指南](keyframe-generation-guide.md)
- [分段视频生成指南](segment-video-generation-guide.md)
- [背景音乐生成指南](background-music-guide.md)
- [旁白生成指南](voiceover-guide.md)
- [视频合并指南](video-merging-guide.md)
