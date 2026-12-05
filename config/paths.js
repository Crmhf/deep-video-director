/**
 * 产物目录路径解析（Node 侧）
 *
 * 单一事实来源是 config/paths.json，Python 侧读同一份文件（config/paths.py）。
 * 目录约定：
 *   <videoRoot>/<YYYYMMDD>/<作品名>/          成片（最终交付）
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/     过程文件
 *   <videoRoot>/<YYYYMMDD>/<作品名>/temp/<素材类型>/   关键帧 / 分段视频 / 音频 / 字幕 / 文档
 *
 * 作品名来源优先级：--work 参数 > DVP_WORK 环境变量 > "未命名作品"
 * 日期来源优先级：DVP_DATE 环境变量 > 当前日期
 */

const fs = require('fs');
const path = require('path');

const CFG = require('./paths.json');

const DEFAULT_WORK = '未命名作品';

function dateStamp(date) {
  const d = date || new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}${m}${day}`;
}

/** <videoRoot>/<YYYYMMDD> */
function dateDir(date, env) {
  const e = env || process.env;
  const stamp = e.DVP_DATE || dateStamp(date);
  return path.join(CFG.videoRoot, stamp);
}

/** <videoRoot>/<YYYYMMDD>/<作品名> —— 成片目录 */
function workDir(work, date, env) {
  return path.join(dateDir(date, env), work);
}

/** <作品名>/temp */
function tempDir(work, date, env) {
  return path.join(workDir(work, date, env), CFG.tempDirName || 'temp');
}

/** <作品名>/temp/<素材类型> */
function materialDir(work, kind, date, env) {
  const name = (CFG.materialDirs || {})[kind];
  if (!name) {
    throw new Error(
      `未知素材类型 "${kind}"，可选：${Object.keys(CFG.materialDirs || {}).join(', ')}`
    );
  }
  return path.join(tempDir(work, date, env), name);
}

/** 建目录并返回该路径 */
function ensureDir(dir) {
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

/** 从命令行/环境解析作品名 */
function resolveWork(argv, env) {
  const a = argv || process.argv.slice(2);
  const e = env || process.env;

  const eq = a.find(arg => arg.startsWith('--work='));
  if (eq) return eq.slice('--work='.length);

  const i = a.indexOf('--work');
  if (i >= 0 && a[i + 1] && !a[i + 1].startsWith('--')) return a[i + 1];

  return e.DVP_WORK || DEFAULT_WORK;
}

module.exports = {
  CFG,
  DEFAULT_WORK,
  dateStamp,
  dateDir,
  workDir,
  tempDir,
  materialDir,
  ensureDir,
  resolveWork,
};
