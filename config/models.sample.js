/**
 * 模型配置文件（模板）
 * 保存所有视频构建相关的模型服务配置
 *
 * 使用说明：
 * 1. 复制此文件为 models.js：cp models.sample.js models.js
 * 2. 把 config/key.sample.md 复制成 ak/key.md，填写真实的 API Key
 * 3. models.js 与本模板都从 ak/key.md 读密钥，本文件不含任何真实凭据
 * 4. ak/ 目录与 models.js 都已在 .gitignore 中，不会被提交到版本库
 */

const fs = require('fs');
const path = require('path');

/**
 * 从 ak/key.md 读密钥。格式：`- <配置段>.<字段>: <值>`。
 * 文件缺失、格式不匹配一律按空字符串处理，不让 require 失败。
 */
function loadKeys(file) {
  const out = {};
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch (e) {
    console.warn('[config/models.js] 未找到 ' + file + '，所有 apiKey 为空');
    return out;
  }
  for (const line of text.split('\n')) {
    const m = line.match(/^\s*[-*]\s*([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\s*[:=]\s*(\S+)\s*$/);
    if (m) out[m[1] + '.' + m[2]] = m[3];
  }
  return out;
}

const KEYS = loadKeys(path.join(__dirname, '..', 'ak', 'key.md'));

module.exports = {
  // ========== 本地视频服务 ==========
  // docker：/home/cfcloud/webapp/docker/vllmomni11446
  // 宿主机 11446 端口由 vllm11446-proxy（nginx 准入控制）接管，后端容器不直接
  // 发布宿主机端口。服务未启用 --api-key，不需要鉴权。
  // 若本机没起这个容器，脚本会明确提示：
  //   cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d
  videoLocal: {
    baseUrl: 'http://127.0.0.1:11446/v1',
    apiKey: '',
    models: {
      video: 'wan2.2-ti2v-5b'   // 分段视频（文生视频 + 图生视频）
    },
    endpoints: {
      submit: '/videos',                   // POST multipart/form-data
      status: '/videos/{video_id}',        // GET 轮询；status 在响应顶层
      content: '/videos/{video_id}/content' // GET 下载 MP4（响应体无 url 字段，只能走这里）
    },
    // 准入控制在途量达到上限时，nginx 准入层返回 429 + Retry-After
    admission: { maxDepth: 3, retryAfterSeconds: 120 },
    // 轮询：实测 5 秒片段单段生成约 465s，45 分钟是安全上限
    poll: { intervalMs: 5000, timeoutMs: 2700000 },
    // 本地模型只认这两个桶（请求尺寸会被对齐到 32 的倍数，实测 1280x720 → 1280x704）
    supportedSizes: { '9:16': '704x1280', '16:9': '1280x704' }
  },

  // ========== 文本模型路由（写文案、做决策、提炼要点时用） ==========
  // 2026-12-07 实测后调整：flash 系最快且稳定，作为主力；
  // 27B 写得最好但经常排队超时（实测单请求 >40s 无响应），放在第三档兜底。
  //   primary  mimo-v2.6-flash        主力：复杂文案、批量重写（1-9s）
  //   overflow mimo-v2.6-pro-ultraspeed 第二快档（1.5s），flash 挂了接上
  //   pro      qwen3.8-27b            质量最好，但要排队；调用前先测连通性
  //   fast     qwen3.5-9b             急用、铺量、机械改写（0.3s）
  // glm-5.3-flash 暂不可用：dozimi 网关与 mimo 端点都返回 model_not_found /
  // Unsupported model，网关模型清单里也没有 GLM，本机没有智谱凭据。
  //   ——将来智谱通道开通后，把新模型加进 fallbackOrder 即可。
  textRouting: {
    primary: { model: 'mimo-v2.6-flash', service: 'mimo', note: '主力，快且稳' },
    overflow: { model: 'mimo-v2.6-pro-ultraspeed', service: 'mimo', note: '第二快档' },
    pro: { model: 'qwen3.8-27b', service: 'douzimi', note: '质量最好，需排队' },
    fast: { model: 'qwen3.5-9b', service: 'douzimi', note: '急用/批量铺量' },
    fallbackOrder: ['primary', 'overflow', 'pro', 'fast'],
    advice: '一次调用超时（>=25s）或返回空内容就降到下一档重试，不要死等。批量任务并发 10-12 即可，再高会把网关压垮（实测会开始返 502）。'
  },

  // ========== douzimi 统一网关 ==========
  // 只承载文本创作与视觉理解；分段视频已迁到本地 videoLocal。
  // （语音转文字已迁移到 mimo）
  douzimi: {
    baseUrl: 'http://cf.douzimi.com:58728/v1',
    apiKey: KEYS['douzimi.apiKey'] || '',
    models: {
      text: 'qwen3.8-27b',      // 文本创作
      textSmall: 'qwen3.5-9b',  // 小文本
      vision: 'qwen3vl-8b'      // 视觉理解
    },
    endpoints: {
      chat: '/chat/completions'
      // 旧语音转文字路径 /audio/transcriptions（qwen3-asr）上游持续 500，已弃用
    }
  },

  // ========== MiniMax 图片服务（关键帧文生图 + 图片编辑） ==========
  // 文档：https://platform.minimaxi.com/docs
  image: {
    baseUrl: 'https://api.minimax.cn/v1',
    apiKey: KEYS['image.apiKey'] || '',
    models: {
      generate: 'MiniMax-H3-Image',
      generateFast: 'MiniMax-H3-Image-Highspeed',
      edit: 'MiniMax-H3-Image'
    },
    endpoints: {
      generate: '/images/generations',
      edit: '/images/edits'
    },
    sizeLimits: { minArea: 655360, maxArea: 20000000 }
  },

  // ========== MiniMax 语音服务（TTS / ASR 的降级路径） ==========
  // mimo TTS 无法确定效果或失败 → 同步语音合成 speech-2.8-hd / speech-2.8-turbo
  // mimo ASR 结果不确定或失败 → asr-1.0 交叉复核
  // 文档：https://platform.minimaxi.com/docs/guides/speech-t2a-websocket
  //       https://platform.minimaxi.com/docs/guides/speech-to-text
  speech: {
    baseUrl: 'https://api.minimax.cn/v1',
    apiKey: KEYS['speech.apiKey'] || '',
    models: {
      tts: 'speech-2.8-hd',        // 同步语音合成：情绪渲染融合语气词
      ttsFast: 'speech-2.8-turbo', // 同步语音合成：极致速度
      asr: 'asr-1.0'               // 语音转文字
    },
    endpoints: {
      t2a: '/t2a_v2',              // 同步语音合成，JSON，单次 ≤10000 字符
      asr: '/speech_to_text'       // 一次性识别，multipart/form-data
    },
    // t2a_v2 实测：audio_setting.sample_rate 只接受 32000；output_format=hex 需十六进制解码
    ttsDefaults: { sampleRate: 32000, bitrate: 128000, format: 'wav', channel: 1, outputFormat: 'hex' }
  },

  // ========== MIMO TTS 语音服务 ==========
  // 服务地址：https://mimo.mi.com/models/zh-CN/mimo-v2.5-tts
  // tp- 开头的 Token Plan 密钥必须使用对应区域端点（国内为 token-plan-cn）
  mimo: {
    baseUrl: 'https://token-plan-cn.xiaomimimo.com',
    apiKey: KEYS['mimo.apiKey'] || '',
    models: {
      tts: 'mimo-v2.5-tts',
      voiceClone: 'mimo-v2.5-tts-voiceclone',
      voiceDesign: 'mimo-v2.5-tts-voicedesign',
      asr: 'mimo-v2.5-asr'          // 语音转文字；走 /v1/chat/completions 的 input_audio 部件
    },
    endpoints: {
      chat: '/v1/chat/completions',
      asr: '/v1/chat/completions'
    },
    builtInVoices: {
      冰糖: { gender: 'female', description: '清甜明亮，适合活泼少女' },
      茉莉: { gender: 'female', description: '温婉柔和，适合温柔知性' },
      苏打: { gender: 'female', description: '清爽利落，适合职场女性' },
      白桦: { gender: 'male', description: '沉稳温厚，适合成熟男性' },
      Milo: { gender: 'male', description: '英文男声，适合年轻男性' },
      Dean: { gender: 'male', description: '英文男声，成熟稳重' }
    },
    // skill 自带克隆音色清单以 references/reference-asset-library.md 为权威
    cloneVoices: {}
  },

  // ========== 视频构建配置 ==========
  // ratios 同时决定关键帧 size；取值必须满足 image.sizeLimits 的面积下限
  // 注意：本地视频模型（wan2.2-ti2v-5b）只支持 9:16 与 16:9 两个桶，
  // 4:3 / 3:4 / 1:1 仅可用于关键帧图片，用作视频请求会落到 832x480 比例跑偏。
  // 视频请求的实际分辨率见 videoLocal.supportedSizes（尺寸会被对齐到 32 的倍数）。
  video: {
    ratios: {
      '9:16': { width: 720, height: 1280, size: '720x1280', label: '9:16 竖屏' },
      '16:9': { width: 1280, height: 720, size: '1280x720', label: '16:9 横屏' },
      '4:3': { width: 1024, height: 768, size: '1024x768', label: '4:3 传统' },
      '3:4': { width: 768, height: 1024, size: '768x1024', label: '3:4 竖版' },
      '1:1': { width: 1024, height: 1024, size: '1024x1024', label: '1:1 方形' }
    },
    durations: { short: 2, medium: 3, long: 5 },
    defaults: { ratio: '9:16', segmentDuration: 3, videoResolution: '720p' }
  },

  // ========== 字幕配置 ==========
  subtitle: {
    positions: ['bottom', 'top', 'center'],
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
