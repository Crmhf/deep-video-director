/**
 * 合并分段视频 + 旁白 + 背景音乐，烧录字幕出成片
 *
 * 目录约定（走 config/paths.js）：
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/videos/     分段视频（输入）
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/audio/      旁白 + 背景音乐（输入）
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/subtitles/ 字幕.srt
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/            合并中间产物
 *   <videoRoot>/<YYYYMMDD>/<作品名>/<作品名>-成片-vN.mp4   成片（版本号递增）
 *
 * 用法：
 *   node scripts/classical-poem/merge-video.js --work 静夜思
 *   node scripts/classical-poem/merge-video.js --work 静夜思 --segments /path/to/segments.json
 */

const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const paths = require('../../config/paths.js');
const { loadPlan, announce } = require('./_common.js');

let plan;

function formatSrtTime(seconds) {
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = Math.floor(seconds % 60);
  const ms = Math.floor((seconds % 1) * 1000);
  return `${String(hrs).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')},${String(ms).padStart(3, '0')}`;
}

function generateSrt() {
  let srt = '';
  plan.segments.forEach((seg, idx) => {
    srt += `${idx + 1}\n`;
    srt += `${formatSrtTime(seg.start)} --> ${formatSrtTime(seg.end)}\n`;
    srt += `${seg.text}\n\n`;
  });
  const srtPath = path.join(plan.subtitlesDir, '字幕.srt');
  fs.writeFileSync(srtPath, srt);
  console.log(`已保存：${srtPath}`);
  return srtPath;
}

function mergeVideos() {
  const listPath = path.join(plan.tempDir, 'video-list.txt');
  const listContent = plan.segments
    .map(seg => `file '${path.join(plan.videosDir, `分段${seg.segment}.mp4`)}'`)
    .join('\n');
  fs.writeFileSync(listPath, listContent);

  const outputPath = path.join(plan.tempDir, '合并视频.mp4');
  execSync(`ffmpeg -y -f concat -safe 0 -i "${listPath}" -c copy "${outputPath}"`, { stdio: 'inherit' });
  console.log(`已保存：${outputPath}`);
  return outputPath;
}

function mergeVoiceovers() {
  const inputs = plan.segments
    .map(seg => `-i "${path.join(plan.audioDir, `分段${seg.segment}-旁白.wav`)}"`)
    .join(' ');

  const outputPath = path.join(plan.tempDir, '合并旁白.wav');
  execSync(
    `ffmpeg -y ${inputs} -filter_complex "concat=n=${plan.segments.length}:v=0:a=1" "${outputPath}"`,
    { stdio: 'inherit' }
  );
  console.log(`已保存：${outputPath}`);
  return outputPath;
}

function mixAudio(totalSeconds) {
  const voiceoverPath = path.join(plan.tempDir, '合并旁白.wav');
  const bgmPath = path.join(plan.audioDir, '背景音乐.mp3');
  const outputPath = path.join(plan.tempDir, '混合音频.wav');

  if (!fs.existsSync(bgmPath)) {
    throw new Error(`缺少背景音乐：${bgmPath}`);
  }

  execSync(
    `ffmpeg -y -i "${voiceoverPath}" -i "${bgmPath}" -filter_complex ` +
    `"[0:a]volume=1.0[voice];[1:a]aloop=loop=-1:size=2e+09,atrim=0:${totalSeconds},volume=0.15[bgm];` +
    `[voice][bgm]amix=inputs=2:duration=longest:dropout_transition=0[out]" -map "[out]" "${outputPath}"`,
    { stdio: 'inherit' }
  );
  console.log(`已保存：${outputPath}`);
  return outputPath;
}

function addSubtitlesAndFinalize(srtPath) {
  const videoPath = path.join(plan.tempDir, '合并视频.mp4');
  const audioPath = path.join(plan.tempDir, '混合音频.wav');

  paths.ensureDir(plan.workDir);

  // 版本号递增，不覆盖旧版本
  const existingVersions = fs.readdirSync(plan.workDir)
    .filter(f => f.startsWith(`${plan.work}-成片-v`) && f.endsWith('.mp4'))
    .map(f => {
      const match = f.match(/v(\d+)\.mp4$/);
      return match ? parseInt(match[1], 10) : 0;
    });
  const nextVersion = (existingVersions.length > 0 ? Math.max(...existingVersions) : 0) + 1;
  const outputPath = path.join(plan.workDir, `${plan.work}-成片-v${nextVersion}.mp4`);

  // 第一步：合并视频与音频
  const tempVideoPath = path.join(plan.tempDir, '合并音视频.mp4');
  execSync(
    `ffmpeg -y -i "${videoPath}" -i "${audioPath}" -c:v copy -c:a aac -b:a 192k -ar 44100 -ac 2 -shortest "${tempVideoPath}"`,
    { stdio: 'inherit' }
  );

  // 第二步：烧录字幕（先用系统默认字体，避免 force_style 解析问题）
  execSync(
    `ffmpeg -y -i "${tempVideoPath}" -vf "subtitles='${srtPath}':charenc=UTF-8" -c:v libx264 -preset fast -crf 20 -c:a copy -r 30 "${outputPath}"`,
    { stdio: 'inherit' }
  );

  console.log(`成片已保存：${outputPath}`);
  return outputPath;
}

function main() {
  plan = loadPlan();
  announce(plan);

  paths.ensureDir(plan.tempDir);
  paths.ensureDir(plan.subtitlesDir);

  const totalSeconds = Math.max(...plan.segments.map(s => s.end));

  generateSrt();
  mergeVideos();
  mergeVoiceovers();
  mixAudio(totalSeconds);
  const outputPath = addSubtitlesAndFinalize(path.join(plan.subtitlesDir, '字幕.srt'));

  console.log(`\n✅ ${plan.work} 成片生成完成：${outputPath}`);
}

try {
  main();
} catch (err) {
  console.error('❌ 合并失败：', err.message);
  process.exitCode = 1;
}
