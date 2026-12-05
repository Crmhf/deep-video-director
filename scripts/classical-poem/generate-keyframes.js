/**
 * 生成关键帧（文生图）
 *
 * 关键帧走 MiniMax 图片服务（config.image），产物落到
 * <videoRoot>/<YYYYMMDD>/<作品名>/temp/images/分段NN-关键帧.png
 *
 * 用法：
 *   node scripts/classical-poem/generate-keyframes.js --work 静夜思
 *   node scripts/classical-poem/generate-keyframes.js --work 静夜思 --segments /path/to/segments.json
 */

const fs = require('fs');
const path = require('path');

const config = require('../../config/models.js');
const paths = require('../../config/paths.js');
const { loadPlan, announce } = require('./_common.js');

async function generateImage(prompt, segment, size) {
  const response = await fetch(`${config.image.baseUrl}${config.image.endpoints.generate}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${config.image.apiKey}`
    },
    body: JSON.stringify({
      model: config.image.models.generate,
      prompt: prompt,
      n: 1,
      size: size
    })
  });

  if (!response.ok) {
    const text = await response.text();
    throw new Error(`分段 ${segment} 失败：${response.status} ${text}`);
  }

  const data = await response.json();
  // 图片接口返回 URL（不是 base64），必须立即下载落盘
  const url = data.data?.[0]?.url;
  if (!url) {
    throw new Error(`分段 ${segment} 未返回图片 URL：${JSON.stringify(data).slice(0, 300)}`);
  }

  const img = await fetch(url);
  if (!img.ok) {
    throw new Error(`分段 ${segment} 下载失败：${img.status}`);
  }

  return Buffer.from(await img.arrayBuffer());
}

async function main() {
  const plan = loadPlan();
  announce(plan);

  // 9:16 竖屏；面积必须满足 config.image.sizeLimits（>= 655360）
  const size = plan.size;
  const area = size.split('x').reduce((a, b) => a * Number(b), 1);
  const limits = config.image.sizeLimits;
  if (area < limits.minArea || area > limits.maxArea) {
    throw new Error(
      `关键帧尺寸 ${size}（面积 ${area}）超出图片服务允许范围 ` +
      `[${limits.minArea}, ${limits.maxArea}]，换 config.video.ratios 里的取值。`
    );
  }

  paths.ensureDir(plan.imagesDir);

  const failed = [];
  for (const item of plan.segments) {
    try {
      const buffer = await generateImage(item.keyframePrompt, item.segment, size);
      const outputPath = path.join(plan.imagesDir, `分段${item.segment}-关键帧.png`);
      fs.writeFileSync(outputPath, buffer);
      console.log(`已保存：${outputPath}`);
    } catch (err) {
      console.error(`分段 ${item.segment} 失败：${err.message}`);
      failed.push(item.segment);
    }
  }

  if (failed.length > 0) {
    console.error(`失败分段：${failed.join(', ')}`);
    process.exitCode = 1;
  }
}

main().catch(err => {
  console.error(err.message);
  process.exitCode = 1;
});
