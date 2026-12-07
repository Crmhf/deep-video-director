#!/usr/bin/env node
/**
 * 文本模型调用（带多档降级路由）。
 *
 * 默认链路（config/models.js 的 textRouting.fallbackOrder）：
 *   mimo-v2.6-flash → glm-5.3-flash → glm-5.4 → qwen3.5-9b → mimo-v2.6-pro-ultraspeed
 * 任一档超时或返回空内容就降到下一档，不死等。
 * 需要 27B 的最好质量时用 --tier best（它要排队，不进批量链路）。
 *
 * GLM 系列是 thinking 模型：token 预算会被 reasoning_content 吃掉，
 * 导致 content 空或被截断。本工具按 config.textRouting.thinkingOff 自动关掉 thinking。
 *
 * 用法：
 *   node tools/text_call.js --prompt "写一句 10 字标题"
 *   node tools/text_call.js --prompt-file /tmp/p.txt --max-tokens 1200 --json
 *   node tools/text_call.js --prompt "..." --tier fast      # 急用，直接走 9B
 *   node tools/text_call.js --prompt "..." --tier overflow  # 指定 glm-5.3-flash
 *
 * 参数：
 *   --prompt / --prompt-file   输入（二选一）
 *   --complexity               auto(默认，按提示词长度与指令粗判) | simple | medium | complex
 *                               simple→快模型优先，complex→质量档优先
 *   --tier                     直接指定某档，跳过分级：primary | overflow | quality | fast | pro | best
 *   --max-tokens               默认 1200
 *   --temperature              默认 0.7
 *   --timeout                  单次请求超时秒数，默认 90
 *   --json                     输出 JSON（含实际用的模型与各档耗时）
 *
 * 密钥来自 ak/key.md（由 config/models.js 读取），本文件不含任何凭据。
 */
'use strict';

const fs = require('fs');
const path = require('path');

const CONFIG = require(path.join(__dirname, '..', 'config', 'models.js'));

function parseArgs(argv) {
  const a = { tier: 'auto', complexity: 'auto', maxTokens: 1200, temperature: 0.7,
              timeout: 90, json: false };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--prompt') a.prompt = argv[++i];
    else if (k === '--prompt-file') a.promptFile = argv[++i];
    else if (k === '--tier') a.tier = argv[++i];
    else if (k === '--complexity') a.complexity = argv[++i];
    else if (k === '--max-tokens') a.maxTokens = parseInt(argv[++i], 10);
    else if (k === '--temperature') a.temperature = parseFloat(argv[++i]);
    else if (k === '--timeout') a.timeout = parseInt(argv[++i], 10);
    else if (k === '--json') a.json = true;
  }
  return a;
}

/** 按 service 找到该用哪个端点 */
function endpointOf(service) {
  if (service === 'mimo') {
    return { url: CONFIG.mimo.baseUrl.replace(/\/$/, '') + '/v1/chat/completions',
             key: CONFIG.mimo.apiKey };
  }
  return { url: CONFIG.douzimi.baseUrl.replace(/\/$/, '') + '/chat/completions',
           key: CONFIG.douzimi.apiKey };
}

/** GLM 系列是 thinking 模型：默认把 token 预算花在 reasoning_content 上，
 *  content 会空或被截断。批量调用必须显式关掉 thinking。 */
function thinkingOffBody(model) {
  const cfg = (CONFIG.textRouting && CONFIG.textRouting.thinkingOff) || {};
  if (!cfg.models || !cfg.models.includes(model)) return {};
  return cfg.body || { thinking: { type: 'disabled' } };
}

async function callOnce(tierDef, prompt, opts) {
  const ep = endpointOf(tierDef.service);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeout * 1000);
  const t0 = Date.now();
  try {
    const payload = {
      model: tierDef.model,
      messages: [{ role: 'user', content: prompt }],
      max_tokens: opts.maxTokens,
      temperature: opts.temperature,
    };
    Object.assign(payload, thinkingOffBody(tierDef.model));
    const res = await fetch(ep.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + ep.key },
      body: JSON.stringify(payload),
      signal: ctrl.signal,
    });
    if (!res.ok) {
      const body = await res.text();
      throw new Error('HTTP ' + res.status + ' ' + body.slice(0, 160));
    }
    const j = await res.json();
    const msg = (j.choices && j.choices[0] && j.choices[0].message) || {};
    const content = msg.content || '';
    if (!content.trim()) {
      // thinking 没关掉时答案可能落在 reasoning_content 里
      const rc = msg.reasoning_content || '';
      if (rc.trim()) throw new Error('content 为空（模型在 reasoning 里，thinking 没关）');
      throw new Error('返回空内容');
    }
    return { content, ms: Date.now() - t0, model: tierDef.model, service: tierDef.service };
  } finally {
    clearTimeout(timer);
  }
}

/** 复杂度 → 起始档位。简单活给快模型，复杂活才上质量档。 */
const COMPLEXITY_TIERS = {
  simple:  ['fast', 'primary', 'overflow', 'quality', 'pro'],
  medium:  ['primary', 'overflow', 'quality', 'fast', 'pro'],
  complex: ['quality', 'best', 'primary', 'overflow', 'fast', 'pro'],
};

/** 按提示词长度与指令类型粗判复杂度。 */
function guessComplexity(prompt) {
  const p = String(prompt || '');
  const heavy = /(方案|策略|重写|润色|深入|分析|体系|架构|完整|详细|创作|评审|对比|推导)/;
  const light = /(翻译|分类|提取|格式化|列出|统计|简短|一句话|改写成|换成|删掉|标点)/;
  if (p.length > 1500) return 'complex';
  if (heavy.test(p) && p.length > 400) return 'complex';
  if (light.test(p) && p.length < 900) return 'simple';
  return 'medium';
}

async function main() {
  const opts = parseArgs(process.argv);
  let prompt = opts.prompt;
  if (opts.promptFile) prompt = fs.readFileSync(opts.promptFile, 'utf8');
  if (!prompt || !prompt.trim()) {
    console.error('用法：node tools/text_call.js --prompt "..." [--tier auto]');
    process.exit(2);
  }
  const routing = CONFIG.textRouting;
  let tiers;
  if (opts.tier && opts.tier !== 'auto') {
    tiers = [opts.tier];
  } else {
    const cx = opts.complexity && opts.complexity !== 'auto'
      ? opts.complexity
      : guessComplexity(prompt);
    opts.usedComplexity = cx;
    tiers = (routing.complexityTiers && routing.complexityTiers[cx]) || COMPLEXITY_TIERS[cx]
      || routing.fallbackOrder;
  }
  const trail = [];
  for (const name of tiers) {
    const def = routing[name];
    if (!def) { console.error('未知档位: ' + name); process.exit(2); }
    try {
      const r = await callOnce(def, prompt, opts);
      trail.push({ tier: name, model: r.model, ms: r.ms, ok: true });
      if (opts.json) {
        console.log(JSON.stringify({ content: r.content, model: r.model, service: r.service,
                                    ms: r.ms, complexity: opts.usedComplexity || opts.complexity,
                                    trail }, null, 2));
      } else {
        console.log(r.content);
      }
      return;
    } catch (e) {
      trail.push({ tier: name, model: def.model, ok: false, error: String(e.message || e).slice(0, 120) });
    }
  }
  if (opts.json) console.log(JSON.stringify({ error: '所有档位都失败', trail }, null, 2));
  else console.error('所有档位都失败：' + JSON.stringify(trail));
  process.exit(1);
}

main();
