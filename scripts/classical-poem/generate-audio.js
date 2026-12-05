/**
 * 生成旁白（mimo TTS）
 *
 * 产物落到 <videoRoot>/<YYYYMMDD>/<作品名>/temp/audio/分段NN-旁白.wav
 *
 * 用法：
 *   node scripts/classical-poem/generate-audio.js --work 静夜思
 *   node scripts/classical-poem/generate-audio.js --work 静夜思 --segments /path/to/segments.json
 */

const fs = require('fs');
const path = require('path');

const config = require('../../config/models.js');
const paths = require('../../config/paths.js');
const { loadPlan, announce } = require('./_common.js');

async function generateSpeech(item) {
  const response = await fetch(`${config.mimo.baseUrl}${config.mimo.endpoints.chat}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.mimo.apiKey}`
    },
    body: JSON.stringify({
      model: config.mimo.models.tts,
      messages: [
        {
          role: 'user',
          content: '用沉稳温厚的声音，缓慢朗诵一句古诗，语速很慢，留出回味，语气宁静悠远。'
        },
        {
          role: 'assistant',
          content: item.text
        }
      ],
      audio: {
        format: 'wav',
        voice: '白桦'
      }
    })
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`旁白 ${item.segment} 失败：${response.status} ${text}`);
  }

  const data = await response.json();
  const audioBase64 = data.choices?.[0]?.message?.audio?.data;
  if (!audioBase64) {
    throw new Error(`旁白 ${item.segment} 没有音频数据`);
  }

  return Buffer.from(audioBase64, 'base64');
}

async function main() {
  const plan = loadPlan();
  announce(plan);

  paths.ensureDir(plan.audioDir);

  const failed = [];
  for (const item of plan.segments) {
    try {
      const buffer = await generateSpeech(item);
      const outputPath = path.join(plan.audioDir, `分段${item.segment}-旁白.wav`);
      fs.writeFileSync(outputPath, buffer);
      console.log(`已保存：${outputPath}`);
    } catch (err) {
      console.error(`旁白 ${item.segment} 失败：${err.message}`);
      failed.push(item.segment);
    }
  }

  if (failed.length > 0) {
    console.error(`失败分段：${failed.join(', ')}`);
    process.exitCode = 1;
  }

  // 背景音乐：未配置生成服务，由用户把音频放到 temp/audio/背景音乐.mp3
  console.log(`背景音乐请自行放到：${path.join(plan.audioDir, '背景音乐.mp3')}`);
}

main().catch(err => {
  console.error(err.message);
  process.exitCode = 1;
});
