/**
 * 模型配置文件（示例）
 * 保存所有视频构建相关的模型服务配置
 *
 * 使用说明：
 * 1. 复制此文件为 models.js：cp models.sample.js models.js
 * 2. 在 models.js 中填写真实的 API Key
 * 3. models.js 已加入 .gitignore，不会被提交到版本库
 */

module.exports = {
  // ========== MIMO TTS 语音服务 ==========
  // 服务地址：https://mimo.mi.com/models/zh-CN/mimo-v2.5-tts
  mimo: {
    baseUrl: 'https://api.xiaomimimo.com/v1',
    // TODO: 填写真实的 MIMO API Key
    // 获取地址：https://mimo.mi.com/
    apiKey: 'xxxxxx',
    models: {
      // 标准语音合成
      tts: 'mimo-v2.5-tts',
      // 声音克隆
      voiceClone: 'mimo-v2.5-tts-voiceclone',
      // 声音设计
      voiceDesign: 'mimo-v2.5-tts-voicedesign'
    },
    // 可用音色列表
    voices: {
      male: {
        warm: '温厚沉稳青年男声',
        cold: '冷硬自信青年男声',
        magnetic: '磁性沧桑中年男声',
        wise: '慈祥睿智老年男声',
        bright: '明亮高亢青年音',
        calm: '沉静青年男声'
      },
      female: {
        clear: '清透克制年轻女声',
        warm: '温柔治愈成年女声',
        lively: '灵动活泼年轻女声',
        cool: '冷静知性成年女声',
        distant: '清冷疏离年轻女声'
      },
      child: {
        girl: '童真自然女童声',
        boy: '清澈自然少年音'
      }
    }
  },

  // ========== MiniMax 音乐生成服务 ==========
  // 服务地址：https://api.minimaxi.com/v1/music_generation
  minimax: {
    baseUrl: 'https://api.minimaxi.com/v1',
    // TODO: 填写真实的 MiniMax API Key
    // 获取地址：https://www.minimaxi.com/
    apiKey: 'xxxxxx',
    models: {
      // 音乐生成模型
      music: 'music-2.6'
    }
  },

  // ========== 图片和视频生成服务 ==========
  // 图片服务（关键帧）：http://192.168.110.88:11445
  // 视频服务（分段视频）：http://192.168.110.88:11446
  douzimi: {
    image: {
      baseUrl: 'http://192.168.110.88:11445',
      // TODO: 填写真实的 douzimi API Key
      // 获取地址：联系服务管理员
      apiKey: 'xxxxxx',
      model: 'qwen-image-flash'
    },
    video: {
      baseUrl: 'http://192.168.110.88:11446',
      apiKey: 'xxxxxx',
      model: 'wan2.2-ti2v-5b'
    }
  },

  // ========== 视频构建配置 ==========
  video: {
    // 支持的视频比例
    ratios: {
      '9:16': { width: 576, height: 1024, label: '9:16 竖屏' },
      '16:9': { width: 1024, height: 576, label: '16:9 横屏' },
      '4:3': { width: 768, height: 576, label: '4:3 传统' },
      '3:4': { width: 576, height: 768, label: '3:4 竖版' },
      '1:1': { width: 576, height: 576, label: '1:1 方形' }
    },
    // 支持的视频时长
    durations: {
      short: 2,    // 2秒
      medium: 3,   // 3秒
      long: 5      // 5秒
    },
    // 默认配置
    defaults: {
      ratio: '9:16',
      segmentDuration: 3,
      videoResolution: '720p'
    }
  },

  // ========== 字幕配置 ==========
  subtitle: {
    // 字幕位置
    positions: ['bottom', 'top', 'center'],
    // 字幕样式
    styles: {
      default: {
        fontSize: 24,
        fontFamily: 'sans-serif',
        color: '#FFFFFF',
        backgroundColor: 'rgba(0, 0, 0, 0.7)',
        padding: 8
      },
      highlight: {
        fontSize: 28,
        fontFamily: 'sans-serif',
        color: '#FFD700',
        backgroundColor: 'rgba(0, 0, 0, 0.8)',
        padding: 10
      }
    }
  }
};
