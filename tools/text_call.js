#!/usr/bin/env node
/**
 * 文本模型调用（带三档降级路由）。
 *
 * 为什么要它：27B 质量最好但并发上限低，一路长请求就能把通道占满；
 * 批量任务必须能在超时后自动降到 mimo-flash / 9B，而不是死等。
 *
 * 用法：
 *   node tools/text_call.js --prompt "写一句 10 字标题"
 *   node tools/text_call.js --prompt-file /tmp/p.txt --max-tokens 1200 --json
 *   node tools/text_call.js --prompt "..." --tier fast        # 急用，直接走 9B
 *   node tools/text_call.js --prompt "..." --tier overflow    # 27B 排队时用 mimo
 *
 * 参数：
 *   --prompt / --prompt-file   输入（二选一）
 *   --tier                     auto(默认) | primary | overflow | fast | fastPro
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
  const a = { tier: 'auto', maxTokens: 1200, temperature: 0.7, timeout: 90, json: false };
  for (let i = 2; i < argv.length; i++) {
    const k = argv[i];
    if (k === '--prompt') a.prompt = argv[++i];
    else if (k === '--prompt-file') a.promptFile = argv[++i];
    else if (k === '--tier') a.tier = argv[++i];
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

async function callOnce(tierDef, prompt, opts) {
  const ep = endpointOf(tierDef.service);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), opts.timeout * 1000);
  const t0 = Date.now();
  try {
    const res = await fetch(ep.url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + ep.key },
      body: JSON.stringify({
        model: tierDef.model,
        messages: [{ role: 'user', content: prompt }],
        max_tokens: opts.maxTokens,
        temperature: opts.temperature,
      }),
      signal: ctrl.signal,
    });
    if (!res.ok) {
      const body = await res.text();
      throw new Error('HTTP ' + res.status + ' ' + body.slice(0, 160));
    }
    const j = await res.json();
    const content = (j.choices && j.choices[0] && j.choices[0].message.content) || '';
    if (!content.trim()) throw new Error('返回空内容');
    return { content, ms: Date.now() - t0, model: tierDef.model, service: tierDef.service };
  } finally {
    clearTimeout(timer);
  }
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
  let tiers = (routing.fallbackOrder || ['primary', 'overflow', 'fast']);
  if (opts.tier && opts.tier !== 'auto') tiers = [opts.tier];
  const trail = [];
  for (const name of tiers) {
    const def = routing[name];
    if (!def) { console.error('未知档位: ' + name); process.exit(2); }
    try {
      const r = await callOnce(def, prompt, opts);
      trail.push({ tier: name, model: r.model, ms: r.ms, ok: true });
      if (opts.json) {
        console.log(JSON.stringify({ content: r.content, model: r.model, service: r.service,
                                    ms: r.ms, trail }, null, 2));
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
