/**
 * classical-poem 脚本的共享工具
 *
 * 统一解决三件事：
 * 1. 作品名（--work / DVP_WORK），不再硬编码「静夜思」
 * 2. 分段内容来源（--segments / DVP_SEGMENTS / 内置示例）
 * 3. 产物目录（走 config/paths.js，不再用 skill 内部的 temp/ 与 output/）
 */

const fs = require('fs');
const path = require('path');

const paths = require('../../config/paths.js');

const SKILL_DIR = path.resolve(__dirname, '../..');
const DEFAULT_SEGMENTS = path.join(SKILL_DIR, 'modes/classical-poem/assets/segments.sample.json');

/** 取 --name <value> 或 --name=value 形式的参数值 */
function argValue(argv, name) {
  const eq = argv.find(a => a.startsWith(`--${name}=`));
  if (eq) return eq.slice(name.length + 3);
  const i = argv.indexOf(`--${name}`);
  if (i >= 0 && argv[i + 1] && !argv[i + 1].startsWith('--')) return argv[i + 1];
  return null;
}

/**
 * 解析本次构建的完整方案。
 * 返回 { work, size, seconds, segments, segmentsFile, workDir, tempDir, ... }
 */
function loadPlan(argv, env) {
  const a = argv || process.argv.slice(2);
  const e = env || process.env;

  const work = paths.resolveWork(a, e);
  const segmentsFile = argValue(a, 'segments') || e.DVP_SEGMENTS || DEFAULT_SEGMENTS;

  if (!fs.existsSync(segmentsFile)) {
    throw new Error(
      `分段文件不存在：${segmentsFile}\n` +
      `用 --segments <file.json> 指定，或复制 modes/classical-poem/assets/segments.sample.json 作为模板。`
    );
  }

  const plan = JSON.parse(fs.readFileSync(segmentsFile, 'utf-8'));
  if (!Array.isArray(plan.segments) || plan.segments.length === 0) {
    throw new Error(`分段文件没有 segments 数组：${segmentsFile}`);
  }

  const workDir = paths.workDir(work, null, e);
  const tempDir = paths.tempDir(work, null, e);

  return {
    work,
    size: plan.size || '720x1280',
    seconds: String(plan.seconds || '5'),
    segments: plan.segments,
    segmentsFile,
    workDir,
    tempDir,
    imagesDir: paths.materialDir(work, 'images', null, e),
    videosDir: paths.materialDir(work, 'videos', null, e),
    audioDir: paths.materialDir(work, 'audio', null, e),
    subtitlesDir: paths.materialDir(work, 'subtitles', null, e),
    docsDir: paths.materialDir(work, 'docs', null, e),
  };
}

/** 统一打印本次构建的落盘位置 */
function announce(plan) {
  console.log(`作品：${plan.work}`);
  console.log(`分段来源：${plan.segmentsFile}`);
  console.log(`成片目录：${plan.workDir}`);
  console.log(`过程目录：${plan.tempDir}`);
}

module.exports = { SKILL_DIR, DEFAULT_SEGMENTS, argValue, loadPlan, announce };
