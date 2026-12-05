/**
 * 生成分段视频（图生视频）
 *
 * 走本机 vLLM-Omni 服务（config.videoLocal，http://127.0.0.1:11446/v1），
 * 不再绕公网网关。
 *
 * 本地服务的 API 形状（与远端网关不同，勿照抄网关那套）：
 *   提交  POST {baseUrl}/videos              multipart/form-data
 *   轮询  GET  {baseUrl}/videos/{id}         status 在响应顶层
 *   下载  GET  {baseUrl}/videos/{id}/content 响应体没有 url 字段，只能走这里
 *
 * 用法：
 *   node scripts/classical-poem/generate-videos.js --work 静夜思
 *   node scripts/classical-poem/generate-videos.js --work 静夜思 --segments /path/to/segments.json
 */

const fs = require('fs');
const path = require('path');

const config = require('../../config/models.js');
const { loadPlan, announce } = require('./_common.js');

const videoCfg = config.videoLocal;
const ENDPOINTS = videoCfg.endpoints;
const POLL = videoCfg.poll;

const SUCCESS_STATES = ['completed'];
const FAIL_STATES = ['failed'];
const PENDING_STATES = ['queued', 'in_progress'];

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

/** 端点模板展开：/videos/{video_id} -> /videos/video_gen_xxx */
function endpoint(template, vars) {
  return template.replace(/\{(\w+)\}/g, (_, k) => vars[k]);
}

/** 服务没起来时给明确指引，而不是笼统的网络错误 */
function explainNetworkError(err) {
  const cause = err && (err.cause || err);
  const code = cause && cause.code;
  if (code === 'ECONNREFUSED' || code === 'ENOTFOUND' || code === 'ETIMEDOUT') {
    return new Error(
      `连不上本地视频服务 ${videoCfg.baseUrl}（${code}）。\n` +
      `请先启动：cd /home/cfcloud/webapp/docker/vllmomni11446 && docker compose up -d`
    );
  }
  return err;
}

/**
 * 提交一个分段。队列满时准入层返回 429 + Retry-After，按服务端给的秒数退避重试。
 */
async function submitVideo(prompt, keyframePath, segment) {
  const formData = new FormData();
  formData.append('model', videoCfg.models.video);
  formData.append('prompt', prompt);
  formData.append('seconds', plan.seconds);
  formData.append('size', plan.size);

  const imageBuffer = fs.readFileSync(keyframePath);
  const blob = new Blob([imageBuffer], { type: 'image/png' });
  formData.append('input_reference', blob, path.basename(keyframePath));

  const maxRetries = 5;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    let response;
    try {
      response = await fetch(`${videoCfg.baseUrl}${ENDPOINTS.submit}`, {
        method: 'POST',
        body: formData
      });
    } catch (err) {
      throw explainNetworkError(err);
    }

    if (response.status === 429) {
      const retryAfter =
        parseInt(response.headers.get('retry-after') || '', 10) ||
        videoCfg.admission.retryAfterSeconds;
      const text = await response.text().catch(() => '');
      if (attempt === maxRetries) {
        throw new Error(
          `分段 ${segment} 连续 ${maxRetries + 1} 次被准入层拒绝（429 队列已满），放弃。${text.slice(0, 200)}`
        );
      }
      console.warn(
        `分段 ${segment} 队列已满（429），${retryAfter}s 后重试（第 ${attempt + 1}/${maxRetries} 次）`
      );
      await sleep(retryAfter * 1000);
      continue;
    }

    if (!response.ok) {
      const text = await response.text();
      throw new Error(`分段 ${segment} 提交失败：${response.status} ${text.slice(0, 500)}`);
    }

    return await response.json();
  }

  throw new Error(`分段 ${segment} 提交失败：重试次数耗尽`);
}

/**
 * 轮询任务。status 在响应顶层（不是 body.data.status）。
 * 超时按 45 分钟（本地实测单段 5 秒片段约 465s，10 分钟不够）。
 */
async function pollTask(videoId, segment) {
  const deadline = Date.now() + POLL.timeoutMs;
  const url = `${videoCfg.baseUrl}${endpoint(ENDPOINTS.status, { video_id: videoId })}`;

  while (Date.now() < deadline) {
    let response;
    try {
      response = await fetch(url);
    } catch (err) {
      throw explainNetworkError(err);
    }

    if (!response.ok) {
      const text = await response.text();
      throw new Error(`分段 ${segment} 轮询失败：${response.status} ${text.slice(0, 300)}`);
    }

    const body = await response.json();
    const status = String(body.status || '').toLowerCase();
    const progress = typeof body.progress === 'number' ? body.progress : 0;
    console.log(`分段 ${segment} 状态：${status}，进度 ${progress}%`);

    if (SUCCESS_STATES.includes(status)) {
      return body;
    }

    if (FAIL_STATES.includes(status)) {
      throw new Error(
        `分段 ${segment} 任务失败：${JSON.stringify(body.error || body).slice(0, 500)}`
      );
    }

    if (!PENDING_STATES.includes(status) && status !== '') {
      console.warn(`分段 ${segment} 出现未知状态 "${status}"，继续观察`);
    }

    await sleep(POLL.intervalMs);
  }

  throw new Error(
    `分段 ${segment} 轮询超时（${Math.round(POLL.timeoutMs / 60000)} 分钟），任务 ${videoId} 仍在服务端`
  );
}

/** 下载视频。本地服务的响应体没有 url 字段，只能走 content 端点。 */
async function downloadVideo(videoId, outputPath) {
  const url = `${videoCfg.baseUrl}${endpoint(ENDPOINTS.content, { video_id: videoId })}`;

  let response;
  try {
    response = await fetch(url);
  } catch (err) {
    throw explainNetworkError(err);
  }

  if (!response.ok) {
    const text = await response.text();
    throw new Error(
      `任务 ${videoId} 没有可下载的视频资源（content 端点返回 ${response.status}），未生成占位文件。${text.slice(0, 200)}`
    );
  }

  const buffer = Buffer.from(await response.arrayBuffer());
  if (buffer.length === 0) {
    throw new Error(`任务 ${videoId} 下载到空文件，未生成占位文件`);
  }

  fs.writeFileSync(outputPath, buffer);
  return outputPath;
}

async function processSegment(item) {
  const keyframePath = path.join(plan.imagesDir, `分段${item.segment}-关键帧.png`);
  const outputPath = path.join(plan.videosDir, `分段${item.segment}.mp4`);

  if (!fs.existsSync(keyframePath)) {
    throw new Error(
      `缺少关键帧 ${keyframePath}\n先跑 generate-keyframes.js 生成同一作品的同号分段关键帧。`
    );
  }

  console.log(`提交分段 ${item.segment}...`);
  const task = await submitVideo(item.motionPrompt, keyframePath, item.segment);
  const videoId = task.id || task.task_id;
  if (!videoId) {
    throw new Error(
      `分段 ${item.segment} 提交响应里没有任务 id：${JSON.stringify(task).slice(0, 300)}`
    );
  }
  console.log(`分段 ${item.segment} 任务：${videoId}`);

  await pollTask(videoId, item.segment);
  await downloadVideo(videoId, outputPath);
  console.log(`已保存：${outputPath}`);
}

let plan;

async function main() {
  plan = loadPlan();
  announce(plan);

  const failed = [];
  for (const item of plan.segments) {
    try {
      await processSegment(item);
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
