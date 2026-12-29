import { inferenceView } from './inference.js';
import { releaseUI } from './release.js';
import { poolDemo, poolUI } from './pool.js';

const $ = (s) => document.querySelector(s);
const view = $('#view'),
  sheet = $('#sheet');
const esc = (x) =>
  String(x ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const labels = {
  single: '共用唯一身份',
  same: '多身份集合相同',
  partial: '部分重合',
  distinct: '未见重合',
  unknown: '数据不足',
  missing: '整轮缺测',
};
const glyph = { single: '单', same: '同', partial: '交', distinct: '分', unknown: '?', missing: '–' };
const titles = {
  single: '主备共用唯一矿工身份',
  same: '主备依赖完全相同的多个身份',
  partial: '主备有部分矿工身份重合',
  distinct: '本次快照未见共享身份',
  unknown: '现有数据不足以判断依赖',
};
const statusText = ['未触发阻断条件', '检查未通过', '无法完成判定'];
const path = {
  chart: 'M3 4v16h18M8 15v-4m5 4V5m5 10V8',
  edit: 'M15 5l4 4M4 20l5-1L21 7l-4-4L5 15z',
  time: 'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2',
  run: 'M6 4l13 8-13 8z',
  export: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  box: 'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5M12 12v10',
  warn: 'M12 3 2 21h20zM12 9v5m0 3v.2',
  ok: 'M4 12l5 5L20 6',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.3',
  link: 'M5 12h14m-6-6 6 6-6 6',
  back: 'M19 12H5m6-6-6 6 6 6',
  key: 'M10 14a6 6 0 1 1 2 2l-5 5H3v-4zM16 8h.1',
  close: 'M5 5l14 14M5 19 19 5',
};
const icon = (k) =>
  k
    ? `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path[k]}"/></svg>`
    : '';
const btn = (a, title, cls = '', sym = '', extra = '') =>
  `<button type="button" class="${cls}" data-act="${a}" ${extra}>${icon(sym)}${esc(title)}</button>`;
const tag = (s, label) => `<span class="tag ${s}">${esc(label || labels[s])}</span>`;
const short = (n) =>
  n.split('/').at(-1).replace(/-TEE$/, '').replace('GLM-5.3-Flash-UNCENSORED', 'GLM Flash');
const money = (x) => (x == null ? '无法估价' : x);
const date = (s, full = false) =>
  new Date(+new Date(s) + 28800000)
    .toISOString()
    .slice(full ? 0 : 5, 16)
    .replace('T', ' ');
const note = (t) => `<p class="note">${icon('info')}${esc(t)}</p>`;
const release = releaseUI({ esc, btn, icon, short, note, date });
const pools = poolUI({esc,btn,note,title,icon,short,release,modal,check,view,focusTitle});
let data,
  page = 'result',
  sequence = 0,
  retryAt,
  currentJob,
  draftMode,
  draft,
  selected,
  choices;
let importing = false;
const ann = (t) => ($('#announce').textContent = t);
function message(t = '', error = false) {
  $('#messages').innerHTML = t
    ? `<div class="message ${error ? 'error' : ''}" role="${error ? 'alert' : 'status'}">${esc(t)}</div>`
    : '';
}
function modal(title, body) {
  sheet.innerHTML = `<div class="row"><h2 id="sheetTitle">${esc(title)}</h2>${btn('close', '关闭', 'link', 'close')}</div>${body}`;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
}
async function request(url, body) {
  const res = await fetch(
    url,
    body
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : {},
  );
  const v = await res.json();
  if (v.retry_at) retryAt = Date.parse(v.retry_at);
  if (!res.ok) throw Error(v.detail || '无法读取结果');
  return v;
}
function focusTitle() {
  $('h1')?.focus({ preventScroll: true });
  scrollTo(0, 0);
}
function title(label, controls) {
  return `<div class="title"><h1 tabindex="-1">${label}</h1><div class="actions">${controls}</div></div>`;
}
function stamp() {
  $('#stamp').innerHTML =
    `<span class="lamp">${data.mode === 'live' ? '实时采样' : data.source === 'trial' ? '实测复盘' : importing || data.source === 'live' ? '离线复核' : '离线样例'}</span><time>${date(data.frame.scheduled_at, true)}　UTC+8</time>`;
}
function render(focus = true) {
  if (location.hash === '#benchmark') history.replaceState(null, '', location.pathname + location.search);
  document.title = 'TaoShield · 主备检查';
  stamp();
  const a = data.analysis;
  const sim = a.simulation;
  const controls =
    (data.config.route !== undefined ? btn('native', '原生模型池', 'link', 'box') : '') +
    btn('qualityDemo', '质量验收', 'link', 'chart') +
    btn('benchmark', '90 次实测', 'link') +
    btn('history', '历史回放', 'link', 'time') +
    (sim ? btn('undo', '撤销模拟') : btn('edit', '编辑配置', '', 'edit'));
  if (a.pool) document.title = 'TaoShield · Chutes 模型池';
  view.innerHTML = a.pool ? pools.panel(data) : page === 'history'
      ? historyView()
      : title(sim ? '模拟身份退出' : '主备检查结果', controls) +
        (sim ? simulation(a) : banner(a)) +
        (data.config.route === undefined ? '<div class="message">当前服务为旧版本。<a href="http://127.0.0.1:8768/">打开 v0.4 →</a></div>' : '') +
        (data.config.policy ? release.panel(data) : '') +
        (sim ? '' : dependency(a)) +
        candidates(a) +
        `<div class="row"><small>规则 v${esc(data.rules_version)}　/　${esc(data.source === 'sample' ? '历史样例' : data.source === 'trial' ? '实测前快照' : '公开采样')}　/　${data.timeline.length} 个计划时点</small>${btn('export', '导出证据包', 'link', 'export')}</div>`;
  if (Object.keys(data.differences).length) {
    view.insertAdjacentHTML(
      'afterbegin',
      `<div class="message error">保存结果与复算不一致，页面显示复算结果。 ${btn('diff', '对比差异', 'link')}</div>`,
    );
  }
  if (page === 'history') centerTick();
  else showTrialLinks();
  if (focus) focusTitle();
}
async function showTrialLinks() {
  const slots = [...view.querySelectorAll('[data-model-trial]')];
  if (!slots.length) return;
  try {
    const trial = await loadTrial();
    for (const el of slots) {
      if (!el.isConnected) continue;
      const m = trial.models.find(m => m.name === el.dataset.modelTrial);
      if (!m) continue;
      const a=data.analysis;
      const metric=[a.backup,...a.candidates].find(row=>row.name===m.name)?.trial;
      el.innerHTML = btn('benchmark', metric?.error ? '查看其他时点的工单实测 →' : `历史工单实测 · ${m.passed}/${m.requests} 按时正确 →`, 'link');
      el.title = date(trial.started, true) + ' UTC+8 · 历史工单表现，是否参与判定以发布策略为准';
    }
  } catch {
    // The preflight still works if the independent benchmark is unavailable.
  }
}
function capability(row) {
  const c = row.capabilities;
  return [...c.failed.map((s) => '不满足 ' + s), ...c.missing.map((s) => '待确认 ' + s)].join('、') || '匹配';
}
function banner(a) {
  const d = a.dependency,
    code = a.decision.exit_code;
  const both = [a.primary, a.backup].every((r) => r.capabilities.state === 'pass');
  const text = both ? '主备均匹配' : '主模型 ' + capability(a.primary) + '　备用 ' + capability(a.backup);
  const state = code === 2 ? 'unknown' : code === 1 ? 'single' : d.state;
  const action =
    d.state === 'unknown'
      ? btn('evidence', '查看缺失原因', 'primary', 'info')
      : btn('simulate', '模拟身份退出', 'primary', 'run');
  return `<section class="card banner row ${state}">
 <div><div class="actions"><span class="tag ${state}">${icon(code === 1 ? 'warn' : code === 2 ? 'info' : 'ok')}${statusText[code]}</span><h2>${data.frame.observations === null ? '本轮缺测' : titles[d.state]}</h2></div>
 <div class="sub"><span>任务能力 <b class="${both ? 'ok' : 'bad'}">${esc(text)}</b></span><span>当前退出码 <b>${code}</b></span></div>
 ${a.decision.reasons?.length ? `<p class="gateReason">${a.decision.reasons.map(i=>esc(i.message)).join(' · ')}</p>` : ''}</div>${action}</section>`;
}
function tail(h) {
  const keys = Object.keys({ ...data.analysis.primary.counts, ...data.analysis.backup.counts });
  return (keys.some((k) => k !== h && k.slice(-6) === h.slice(-6)) ? h.slice(0, 8) : '') + '…' + h.slice(-6);
}
function dependency(a) {
  const d = a.dependency,
    [l, r] = [a.primary, a.backup];
  const node = (role, row) =>
    `<button class="node" data-act="evidence" title="${esc(row.name)}"><small>${icon('box')}${role}</small><strong>${esc(short(row.name))}</strong></button>`;
  let chart = '';
  if (d.state === 'single') {
    chart = `<div class="canvas">${node('主模型', l)}<span class="edge">${l.total} 实例</span><button class="node center" data-act="evidence"><small>${icon('key')}同一 hotkey</small><strong><code>${esc(tail(d.shared[0]))}</code></strong></button><span class="edge">${r.total} 实例</span>${node('备用模型', r)}</div>`;
  } else {
    chart = `<div class="split">${node('主模型', l)}${node('备用模型', r)}</div>`;
    if (d.state === 'unknown') {
      const last = data.timeline
        .filter((v) => Date.parse(v.time) < Date.parse(data.frame.scheduled_at) && v.count != null)
        .at(-1);
      chart += `<div class="message">${esc(d.error)}　${last ? '上次有效观测 ' + date(last.time) : '此前暂无有效观测'}</div>`;
    } else {
      const keys = [...new Set([...d.shared, ...Object.keys(l.counts), ...Object.keys(r.counts)])];
      chart += `<div class="track">${keys.map((h) => `<div class="row sectionHead"><code>${esc(tail(h))}</code><span>主模型 ${l.counts[h] || 0}　/　备用 ${r.counts[h] || 0} 实例</span>${d.shared.includes(h) ? tag('partial', '共享') : '<small>单侧可见</small>'}</div>`).join('')}</div>`;
    }
  }
  return `<section class="card"><div class="row sectionHead"><h2>可见依赖</h2>${btn('evidence', '查看实例映射 →', 'link')}</div>${chart}
 <div data-model-trial="${esc(r.name)}" class="backupTrial" data-name="备用 · ${esc(short(r.name))}"></div>
 ${note((l.freshness_unknown || r.freshness_unknown ? '来源新鲜度未知。' : '') + 'hotkey 代表矿工身份，无法据此确定物理机器或机房。两侧仍共享 Chutes 平台。')}</section>`;
}
function simulation(a) {
  const sim = a.simulation,
    keys = Object.keys({ ...a.primary.counts, ...a.backup.counts });
  return `<section class="card"><div class="row sectionHead"><div class="actions"><label for="hotkey">移除身份</label>
 <select id="hotkey">${keys.map((h) => `<option value="${esc(h)}" ${sim.hotkey === h ? 'selected' : ''}>${esc(tail(h))}</option>`).join('')}</select>${tag('partial', '模拟中')}</div>
 <b>原配置 · ${statusText[a.decision.exit_code]}</b></div>
 ${sim.rows
   .map(
     (
       r,
       i,
     ) => `<div class="simrow ${i === 2 ? 'preview' : ''}"><div><label>${['主模型', '原备用', '候选预览'][i]}</label><strong>${esc(short(r.name))}</strong></div>
 <div class="strips" aria-hidden="true">${Array.from({ length: Math.min(30, r.total) }, (_, j) => `<i class="${j < Math.round((Math.min(30, r.total) * r.remaining) / r.total) ? '' : 'lost'}"></i>`).join('')}</div>
 <b class="end ${r.remaining ? 'ok' : 'bad'}">剩余　${r.remaining} / ${r.total}</b></div>`,
   )
   .join('')}
 <div class="track">${note('斜线表示模拟移除，圆点表示保留。仅预览，不改写配置。剩余实例数不等于可承载流量。')}</div></section>`;
}
function candidates(a) {
  const unknown = a.dependency.state === 'unknown',
    empty = !data.config.candidates.length;
  const list = a.candidates
    .map(
      (r, i) => `<div class="candidate"><details><summary>${esc(short(r.name))}</summary>
 <small class="break">${esc(r.name)}</small><p>符合当前候选条件。上线前需按实际任务验证质量、延迟和账单。</p><div data-model-trial="${esc(r.name)}"></div></details>
 <span>${Object.keys(r.counts).length}<span class="priceLabel"> 个身份</span></span>
 <span class="money"><span class="priceLabel">$/次　</span>${esc(r.cost)}</span>${a.simulation?.candidate === r.name ? tag('distinct', '预览中') : btn('candidate', '预览此项 →', 'link', '', `data-i="${i}"`)}</div>`,
    )
    .join('');
  const msg = unknown ? '主备依赖证据不足，暂不能筛选。' : empty ? '未选择候选' : '当前条件下没有匹配项';
  return `<section class="card"><div class="row sectionHead"><h2>可进一步测试 ${unknown ? '' : '(' + a.candidates.length + ')'}</h2>${a.rejected.length ? btn('rejected', '查看排除原因 (' + a.rejected.length + ')', 'link') : ''}</div>
 ${list ? `<div class="candidate head"><span>模型</span><span>可见身份</span><span>估价（美元 / 次）</span><span class="end">固定故障对比</span></div>${list}` : `<div class="empty">${msg}　${btn('edit', '编辑候选池', 'link')}</div>`}
 <small>按输入 ${data.config.usage.input}、输出 ${data.config.usage.output} 个 token 估算　/　预算 ${esc(money(a.budget_usd))} 美元/次　/　目录 ${date(data.catalog.captured_at, true)}</small></section>`;
}
function historyView() {
  const s = data.timeline,
    pos = s.findIndex((v) => v.frame_id === data.selection.frame_id),
    cur = s[pos],
    a = data.analysis;
  const { valid, shared, coverage, longest_single } = data.summary;
  const prev = s[pos - 1],
    change =
      cur.count == null
        ? '暂停推荐'
        : prev?.count != null && prev.count !== cur.count
          ? `可测试候选由 ${prev.count} 项变为 ${cur.count} 项`
          : `可测试候选 ${cur.count} 项`;
  const errors = a.rejected.filter((r) => r.error?.includes('500') || r.error?.includes('Timeout'));
  const controls = btn('home', '返回结果', 'link', 'back') + btn('export', '导出证据包', '', 'export');
  const pick = `<div class="timeControls">${btn('prev', '上一时点', '', '', pos === 0 ? 'disabled' : '')}
 <select id="moment" aria-label="选择时点">${s.map((v, i) => `<option value="${i}" ${i === pos ? 'selected' : ''}>${date(v.time)}　${labels[v.state]}</option>`).join('')}</select>
 ${btn('next', '下一时点', '', '', pos === s.length - 1 ? 'disabled' : '')}</div>`;
  return (
    title('历史回放', controls) +
    `<section class="card">
 <div class="row"><h2 class="break">${esc(short(a.primary.name))}　/　${esc(short(a.backup.name))}</h2><span class="muted">${valid} / ${s.length} 个时点可判定</span></div>
 ${
   s.length === 1
     ? '<p>仅一个时点</p>'
     : `<div class="timeline" aria-label="历史时点">${s.map((v, i) => `<button class="tick ${v.state}" data-i="${i}" data-act="tick" tabindex="${pos === i ? 0 : -1}" aria-pressed="${pos === i}" aria-label="${date(v.time)} ${labels[v.state]}" title="${date(v.time)}　${labels[v.state]}">${glyph[v.state]}</button>`).join('')}</div>
 <div class="row sectionHead"><small>${date(s[0].time)}</small><b id="hint">${date(cur.time)}</b><small>${date(s.at(-1).time)}</small></div>
 <div class="legend">${[...new Set(s.map((v) => v.state))].map((k) => tag(k, glyph[k] + '　' + labels[k])).join('')}</div>
 <div class="track">${pick}</div>`
 }
 <div class="track risk-summary"><span>有效覆盖 <b>${coverage}%</b></span><span>可判定时点中有交集 <b>${shared} / ${valid}</b></span><span>共用唯一身份最长连续 <b>${longest_single} 个时点</b></span></div></section>
 <section class="card"><div class="actions">${tag(cur.state)}<h2>${change}</h2></div>
 ${a.dependency.error ? `<p class="message">${esc(a.dependency.error)}</p>` : ''}
 ${errors.map((r) => `<p class="message">${esc(short(r.name))}　${esc(r.error)}，本时点无法判断其依赖。此记录不能证明模型宕机。</p>`).join('')}
 <div class="row track"><b class="ok break">${a.candidates.map((r) => esc(short(r.name))).join('、')}</b>${btn('home', '查看此时点检查结果 →', 'link')}</div>
 ${a.rejected.length ? btn('rejected', '查看排除原因', 'link') : ''}</section>
 ${note('仅展示主备均在采样计划内的时点。缺测与数据不足均中断连续状态。')}`
  );
}
function centerTick() {
  const active = $('.tick[aria-pressed=true]');
  if (active)
    active.parentElement.scrollLeft =
      active.offsetLeft - active.parentElement.offsetLeft - active.parentElement.clientWidth / 2;
}
function evidence() {
  const a = data.analysis;
  modal(
    '实例与矿工身份',
    [a.primary, a.backup]
      .map((row) => {
        const obs = data.frame.observations?.[row.name];
        return `<h3>${esc(row.name)}</h3><p>任务能力　${esc(capability(row))}</p>
   <small>采集　${obs ? date(obs.started_at, true) : '未采集'}　/　实例 ${obs?.details?.status ?? '—'}　矿工 ${obs?.means?.status ?? '—'}</small>
   ${row.error ? `<div class="message">${esc(row.error)}</div>` : ''}
   ${(obs?.active || [])
     .map(
       (id) => `<div class="entry"><small>实例 ID</small><code>${esc(id)}</code>
   <small>完整 hotkey</small><code>${esc(obs.owners[id]?.join('、') || '未确认')}</code>
   ${obs.owners[id]?.length === 1 ? btn('copy', '复制身份', 'link') : ''}</div>`,
     )
     .join('')}`;
      })
      .join(''),
  );
}
function rejected() {
  const groups = { shared: '共同依赖', capability: '能力缺口', evidence: '证据不足', budget: '超出目录预算',quality:'正确率不足',latency:'P95 超限',cost:'实测均费超限' };
  modal(
    '候选排除原因',
    '<p class="muted">一个模型可能同时不满足多个条件。</p>' +
      Object.entries(groups)
        .map(([key, label]) => {
          const items = data.analysis.rejected.filter((r) => r.issues.some((z) => z.code === key));
          return !items.length
            ? ''
            : `<details open><summary>${label}（${items.length}）</summary>
  ${items
    .map(
      (r) =>
        `<div class="entry">${esc(r.name)}<br><small>${esc(
          r.issues
            .filter((z) => z.code === key)
            .map((z) => z.message)
            .join('、'),
        )}</small></div>`,
    )
    .join('')}</details>`;
        })
        .join(''),
  );
}
function poolList() {
  const search = $('#search').value.toLowerCase();
  const blocked = [$('#a').value.trim(), $('#b').value.trim()];
  $('#pool').innerHTML = choices
    .map((m, i) =>
      blocked.includes(m) || !m.toLowerCase().includes(search)
        ? ''
        : `<label class="check"><input type="checkbox" data-pool="${i}" ${selected.has(m) ? 'checked' : ''}>${esc(m)}</label>`,
    )
    .join('');
  $('#selected').textContent = '已选 ' + [...selected].filter((m) => !blocked.includes(m)).length + ' 个候选';
}
function edit() {
  page = 'edit';
  draft = structuredClone(data.config);
  draftMode = 'offline';
  selected = new Set(draft.candidates);
  choices = Object.keys(data.catalog.models).sort();
  const task = draft.task;
  const num = (label, id, v) =>
    `<label>${label}<input type="number" id="${id}" required min="${id.startsWith('usage') ? 0 : 1}" step="1" value="${v}"></label>`;
  const cb = (label, id, checked) =>
    `<label class="check"><input type="checkbox" id="${id}" ${checked ? 'checked' : ''}>${label}</label>`;
  view.innerHTML =
    title('配置检查', btn('import', '导入证据包') + btn('home', '取消编辑')) +
    `<form class="card" id="config">
 <div class="segment">${btn('offline', '离线回放', '', '', 'aria-pressed="true"')}${btn('live', '实时检查', '', '', 'aria-pressed="false"')}</div>
 <p id="modeHint" class="muted">仅读取本地证据，不发送推理请求。</p>
 <div class="actions preset"><small>快捷样例</small>${btn('example', '共用唯一身份', 'link')}${btn('videoCase', '视频输入不匹配', 'link')}</div>
 <datalist id="models">${choices.map((n) => `<option value="${esc(n)}"></option>`).join('')}</datalist>
 <div class="formGrid two"><label>主模型<input id="a" required list="models" value="${esc(draft.primary)}"></label><label>备用模型<input id="b" required list="models" value="${esc(draft.backup)}"></label></div>
 <h3>任务要求</h3><div class="actions">${['text', 'image', 'video', 'audio'].map((m, i) => cb(['文本输入', '图片输入', '视频输入', '音频输入'][i], m, task.inputs.includes(m))).join('')}
 ${cb('结构化输出', 'structured', task.structured)}${cb('机密计算', 'confidential', task.confidential)}<span class="chip">文本输出</span></div>
 <div class="formGrid">${num('上下文下限', 'context', task.context_min)}${num('最大输出下限', 'output', task.output_min)}
 ${num('输入用量（token）', 'usageIn', draft.usage.input)}${num('输出用量（token）', 'usageOut', draft.usage.output)}</div>
 ${draft.policy ? release.fields(draft,data.analysis.budget_usd) : '<label>预算（美元 / 次）<input id="budget" type="number" min="0" step="any"></label>'}
 <details><summary>候选池　<span id="selected"></span>　/　最多 18 个</summary>
 <div class="actions">${btn('selectAll', '选中其余模型', 'link')}${btn('clear', '清空候选', 'link')}</div>
 <input id="search" aria-label="搜索候选" placeholder="搜索候选模型"><div id="pool"></div>
 <label id="extraWrap" hidden>添加其他实时模型 ID（每行一个）<textarea id="extra"></textarea></label></details>
 <div id="formError" role="alert" class="bad"></div>
 <div class="row track"><small id="dirty">修改后需重新检查</small><button class="primary" id="submit">运行离线检查</button></div></form>`;
  poolList();
  focusTitle();
  $('#config').onsubmit = submit;
  if (draft.policy) release.bind($('#config'));
  else $('#budget').value=draft.budget_usd??'';
  $('#config').oninput = (e) => {
    $('#dirty').textContent = '修改尚未检查';
    $('#b').setCustomValidity('');
    if (['a', 'b', 'search'].includes(e.target.id)) poolList();
    if (e.target.hasAttribute('data-pool')) {
      const m = choices[+e.target.dataset.pool];
      if (e.target.checked) selected.add(m);
      else selected.delete(m);
      const count = [...selected].filter(
        (x) => ![$('#a').value.trim(), $('#b').value.trim()].includes(x),
      ).length;
      $('#selected').textContent = '已选 ' + count + ' 个候选';
    }
  };
}
function setMode(mode) {
  if (mode === draftMode) return;
  draftMode = mode;
  $('.preset').hidden = mode === 'live';
  if (mode === 'live') {
    selected.clear();
    poolList();
  } else if (mode === 'offline') {
    selected = new Set(draft.candidates);
    poolList();
  }
  for (const a of ['live', 'offline'])
    $(`[data-act="${a}"]`).setAttribute('aria-pressed', String(a === mode));
  $('#extraWrap').hidden = mode !== 'live';
  $('#modeHint').textContent =
    mode === 'live'
      ? '仅在提交后读取公开接口。默认只查主备，可展开候选池添加模型。'
      : '仅复用当前本地证据，不发送推理请求。';
  updateCooling();
}
function updateCooling() {
  if (!$('#submit') || $('#submit').dataset.pending) return;
  const left = Math.ceil((retryAt - Date.now()) / 1000);
  const on = draftMode === 'live';
  $('#submit').disabled = on && left > 0;
  $('#submit').textContent = on
    ? left > 0
      ? '已限流，' + left + ' 秒后可重试'
      : '读取公开数据并检查'
    : '运行离线检查';
}
setInterval(updateCooling, 1000);
function submit(e) {
  e.preventDefault();
  const a = $('#a').value.trim(),
    b = $('#b').value.trim();
  if (a === b) {
    $('#b').setCustomValidity('请选择不同的备用模型');
    $('#b').reportValidity();
    $('#b').focus();
    return;
  }
  const inputs = ['text', 'image', 'video', 'audio'].filter((i) => $('#' + i).checked);
  const extra =
    draftMode === 'live'
      ? $('#extra')
          .value.split('\n')
          .map((n) => n.trim())
          .filter(Boolean)
      : [];
  const candidates = [...new Set([...selected, ...extra])].filter((n) => n !== a && n !== b);
  if (!inputs.length || candidates.length > 18) {
    $('#formError').textContent = inputs.length ? '候选不能超过 18 个' : '至少选择一种输入类型';
    return;
  }
  const config = {
    primary: a,
    backup: b,
    candidates,
    task: {
      inputs,
      outputs: ['text'],
      structured: $('#structured').checked,
      confidential: $('#confidential').checked,
      context_min: +$('#context').value,
      output_min: +$('#output').value,
    },
    usage: { input: +$('#usageIn').value, output: +$('#usageOut').value },
    ...(draft.policy ? release.read($('#config')) : {budget_usd:$('#budget').value||null}),
  };
  const body = { mode: draftMode, config };
  if (draftMode === 'offline') {
    body.base_id = data.check_id;
    if (a === data.config.primary && b === data.config.backup) body.frame_id = data.selection.frame_id;
  }
  check(body);
}
async function check(body = {}, resume = null, recheck = '') {
  const seq = ++sequence;
  message();
  const submit = $('#submit');
  if (submit) {
    submit.disabled = true;
    submit.dataset.pending = '1';
    $('#formError').textContent = '';
    $('#dirty').textContent = '正在检查…';
  }
  try {
    let v = resume ? await request('/v1/checks/' + resume) : await request('/v1/checks', body);
    while (v.status === 'running' && seq === sequence) {
      currentJob = v.check_id;
      const msg =
        '实时采集 ' +
        v.done +
        ' / ' +
        v.total +
        (v.initial ? '　前两项 · ' + labels[v.initial.state] + '，其余成员检查中' : '');
      if ($('#dirty')) $('#dirty').textContent = msg;
      message(msg);
      await new Promise((r) => setTimeout(r, 1000));
      if (seq !== sequence) return;
      v = await request('/v1/checks/' + v.check_id);
    }
    if (seq !== sequence) return;
    currentJob = null;
    if (v.status !== 'completed') throw Error(v.error || '检查失败');
    data = v;
    if (!body.base_id) importing = !!body.bundle;
    if (!body.base_id && !body.bundle && v.source === 'sample') sampleNames = Object.keys(v.catalog.models);
    page = 'result';
    message(
      (recheck ? recheck + ' · 同一快照复查，' + statusText[v.analysis.decision.exit_code] + '。未修改线上配置。' : '') + (v.notes || []).join('　') +
        (v.mode === 'live' && retryAt > Date.now() ? '接口限流，暂停至 ' + date(retryAt, true) : ''),
    );
    render();
  } catch (e) {
    if (seq !== sequence) return;
    const msg = e instanceof TypeError ? '本机服务连接中断，请确认 TaoShield 正在运行。' : e.message;
    message(msg, true);
    if (submit && $('#formError')) {
      $('#formError').textContent = msg;
      delete submit.dataset.pending;
      updateCooling();
      $('#dirty').textContent = '修改尚未检查';
      if (msg.includes('chute_id') || msg.includes('备用')) $('#b').focus();
    }
    if (currentJob) $('#messages').insertAdjacentHTML('beforeend', btn('resume', '重新连接原任务'));
    if (!data) view.innerHTML = '<h1>无法载入样例</h1>' + btn('sample', '重试');
  }
}
async function preview(frameId, hotkey = null, candidate = null, focus = false) {
  const seq = ++sequence;
  message('正在更新所选时点…');
  view.setAttribute('aria-busy', 'true');
  const oldFocus = document.activeElement?.dataset.act;
  try {
    const v = await request('/v1/preview', { check_id: data.check_id, frame_id: frameId, hotkey, candidate });
    if (seq !== sequence) return;
    data = v;
    message(v.notes.join('　'));
    render(focus);
    if (page === 'history') {
      const next = ['prev', 'next'].includes(oldFocus) ? $(`[data-act="${oldFocus}"]:not(:disabled)`) : null;
      (next || $('.tick[aria-pressed=true]'))?.focus({ preventScroll: true });
    } else if (!focus) $('#hotkey')?.focus({ preventScroll: true });
    const a = v.analysis;
    ann(
      date(v.frame.scheduled_at) +
        ' ' +
        labels[a.dependency.state] +
        ' ' +
        (a.simulation ? a.simulation.rows.map((r) => short(r.name) + '剩余' + r.remaining).join('，') : ''),
    );
  } catch (e) {
    if (seq !== sequence) return;
    message('无法更新，未应用新的选择。' + e.message, true);
    render(false);
  } finally {
    if (seq === sequence) view.removeAttribute('aria-busy');
  }
}
function jump(i) {
  const f = data.timeline[i];
  if (f) preview(f.frame_id, data.selection.hotkey, data.selection.candidate);
}
function navigate(next) {
  ++sequence;
  view.removeAttribute('aria-busy');
  message();
  page = next;
  render();
}
function exportPanel() {
  const s = data.selection;
  modal(
    '导出证据包',
    `<p>${s.hotkey ? '模拟预览' : '原配置'}　/　规则 v${esc(data.rules_version)}</p><p>${date(data.frame.scheduled_at, true)} UTC+8</p>
 ${s.hotkey ? `<code>${esc(s.hotkey)}</code><p>${esc(s.candidate || '未选择候选')}</p>` : ''}
 <p>JSON 包含完整公开身份、目录、计划时点、任务约束和当前选择。可以断开外网后重新导入。</p>
 ${btn('download', '下载 JSON', 'primary', 'export')}`,
  );
}
async function download() {
  const token = data.preview_id || data.check_id;
  const resp = await fetch('/v1/bundles/' + token);
  if (!resp.ok) throw Error(resp.status === 409 ? '证据尚未生成' : '当前检查已失效，请重新导入');
  const blob = await resp.blob();
  const bundle = JSON.parse(await blob.text());
  if (['frame_id', 'hotkey', 'candidate'].some((k) => bundle.selection[k] !== data.selection[k]))
    throw Error('导出时点发生变化，请重新选择');
  const a = document.createElement('a');
  a.download = 'TaoShield-' + date(data.frame.scheduled_at, true).replace(/[^0-9]/g, '') + '.json';
  a.href = URL.createObjectURL(blob);
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  sheet.close();
}
function videoCase() {
  const primary = 'moonshotai/Kimi-K3-TEE',
    backup = 'dealignai/GLM-5.3-Flash-UNCENSORED-TEE';
  check({
    mode: 'offline',
    frame_id: '0',
    config: {
      primary,
      backup,
      candidates: sampleNames.filter((n) => n !== primary && n !== backup),
      task: { inputs: ['video'] },
    },
  });
}
let sampleNames = [];
function reviewConfig(config, label) {
  sheet.close();
  return check({mode:'offline', base_id:data.check_id, frame_id:data.selection.frame_id,config},null,label);
}
function policyEditor(){
  modal('调整发布策略', `<form id="policyEditor">${release.fields(data.config,data.analysis.budget_usd)}
    ${note('使用当前快照复查，不发起推理或修改线上服务。')}<button class="primary">应用策略并复查</button></form>`);
  const form=$('#policyEditor');
  release.bind(form);
  form.onsubmit=e=>{
    e.preventDefault();
    reviewConfig({...data.config,...release.read(form)},'策略已更新');
  };
}
function saveFix(){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data.analysis.suggestion,null,2)],{type:'application/json'}));
  a.download=data.analysis.pool?'chutes.json':'TaoShield-pool.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
async function qualityDemo(){
  try {
    const bundle=await request('/quality-example.json');
    await check({mode:'offline',bundle});
  } catch {
    message('当前服务缺少质量样例，请打开 v0.4 服务。',true);
  }
}
const actions = {
  qualityDemo,
  native:()=>{page='native';pools.edit(data);},
  poolDemo:()=>check({config:poolDemo}),
  ciHelp:pools.help,
  downloadPool:()=>pools.download(data),
  copyPool:async el=>{
    await navigator.clipboard.writeText(data.analysis.pool.model);
    el.textContent='已复制';
  },
  copyFixedPool:async el=>{
    await navigator.clipboard.writeText(data.analysis.suggestion.model);
    el.textContent='已复制';
  },
  policy:policyEditor,
  trialCheck:()=>check({trial:true}),
  highRisk:()=>check({high_risk:true}),
  proposal:()=>modal('建议配置',data.analysis.pool?pools.proposal(data):release.proposal(data)),
  saveFix,
  copyFix:async el=>{
    await navigator.clipboard.writeText(JSON.stringify(data.analysis.suggestion,null,2));
    el.textContent='已复制';
  },
  adopt:()=>reviewConfig(data.analysis.suggestion,'已采用建议配置'),
  benchmark: () => { location.hash = 'benchmark'; },
  example: () => check(),
  videoCase,
  sample: () => check(),
  home: () => (data ? navigate('result') : check()),
  history: () => navigate('history'),
  edit,
  evidence,
  rejected,
  export: exportPanel,
  download,
  close: () => sheet.close(),
  import: () => $('#upload').click(),
  resume: () => check({}, currentJob),
  live: () => setMode('live'),
  offline: () => setMode('offline'),
  selectAll: () => {
    selected = new Set(choices);
    poolList();
  },
  clear: () => {
    selected.clear();
    $('#extra').value = '';
    poolList();
  },
  simulate: () => preview(data.selection.frame_id, data.analysis.dependency.default_hotkey, null, true),
  undo: () => preview(data.selection.frame_id, null, null, true),
  candidate: (el) =>
    preview(
      data.selection.frame_id,
      data.selection.hotkey || data.analysis.dependency.default_hotkey,
      data.analysis.candidates[+el.dataset.i].name,
      true,
    ),
  prev: () => jump(+$('#moment').value - 1),
  next: () => jump(+$('#moment').value + 1),
  tick: (el) => jump(+el.dataset.i),
  copy: async (el) => {
    await navigator.clipboard.writeText(el.previousElementSibling.textContent);
    el.textContent = '已复制';
  },
  diff: () =>
    modal(
      '复算差异',
      Object.entries(data.differences)
        .map(
          ([key, v]) =>
            `<h3>${esc(key)}</h3><b>导入值</b><pre>${esc(JSON.stringify(v.saved, null, 2))}</pre><b>复算值</b><pre>${esc(JSON.stringify(v.computed, null, 2))}</pre>`,
        )
        .join(''),
    ),
  help: () =>
    modal(
      '判定说明',
      `<p>只分析采样时活跃且已验证的公开实例。相同 hotkey 代表可见矿工身份相同。不同身份仍可能共用物理设施。</p>
 <p>2　证据不足或输入无效<br>1　共用唯一身份或必需能力不符<br>0　未触发阻断条件</p>
 <p>检查未通过是一项建议，不会操作部署系统。跨侧采集时间差超过 120 秒，或响应年龄达到 300 秒时暂停依赖判定。</p>
 <p>标准模式要求候选与原主备均无身份交集。严格模式将同一集中度上限和目录预算用于当前备用与候选，始终阻断共用唯一身份。集中度只反映公开实例分布。</p>
 <p>严格模式按共同集中度从低到高排序。启用工单实测后，相同集中度优先按时正确数更高、P95 更短、实测计费更低者，再比较身份数、目录估价和 ID。离线复盘按快照时点判断，实测批次复盘以批次结束为准。</p>`,
    ),
};
document.addEventListener('click', async (e) => {
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled) return;
  if (view.getAttribute('aria-busy') === 'true' && ['export', 'download'].includes(el.dataset.act)) return;
  try {
    await actions[el.dataset.act](el);
  } catch (err) {
    if (sheet.open) sheet.close();
    message(err.message, true);
  }
});
$('#upload').onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  if (file.size > 11500000) {
    message('文件过大，请选择小于 11.5 MB 的证据包', true);
    return;
  }
  try {
    const bundle = JSON.parse(await file.text());
    if (!bundle?.schema_version) throw Error();
    await check({ mode: 'offline', bundle });
  } catch {
    message('无法导入，请选择完整的 TaoShield JSON 证据包。', true);
  }
};
view.addEventListener('change', (e) => {
  if (e.target.id === 'onlyRisk') {
    view.querySelectorAll('.poolRows [data-ok="true"]').forEach(row=>row.hidden=e.target.checked);
  }
  if (e.target.id === 'hotkey') preview(data.selection.frame_id, e.target.value, data.selection.candidate);
  if (e.target.id === 'moment') jump(+e.target.value);
});
view.addEventListener('keydown', (e) => {
  if (!e.target.matches('.tick')) return;
  const i = +e.target.dataset.i;
  const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: data.timeline.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  const el = $(`.tick[data-i="${next}"]`);
  if (el) {
    el.focus();
    $('#hint').textContent = date(data.timeline[next].time);
  }
});
let dragging = null;
view.addEventListener('pointerdown', (e) => {
  if (e.target.matches('.tick') && e.pointerType === 'mouse') dragging = +e.target.dataset.i;
});
view.addEventListener('pointerover', (e) => {
  if (dragging !== null && e.target.matches('.tick'))
    $('#hint').textContent = '预览 ' + date(data.timeline[+e.target.dataset.i].time);
});
document.addEventListener('pointerup', (e) => {
  if (dragging !== null && e.target.matches('.tick') && dragging !== +e.target.dataset.i)
    jump(+e.target.dataset.i);
  dragging = null;
  if ($('#hint')) $('#hint').textContent = date(data.frame.scheduled_at);
});
let batchPromise;
function loadTrial() {
  batchPromise ??= request('/inference.json').catch(error => {
    batchPromise = null;
    throw error;
  });
  return batchPromise;
}
async function route() {
  if (sheet.open) sheet.close();
  if (location.hash !== '#benchmark') {
    if (data) navigate('result');
    else {
      const demo = new URLSearchParams(location.search).get('demo');
      if(demo==='quality') return qualityDemo();
      await check(demo==='pool' ? {config:poolDemo} : demo==='trial' ? {trial:true} : demo==='high' ? {high_risk:true} : {});
    }
    return;
  }
  const seq = ++sequence;
  page = 'benchmark';
  message();
  view.removeAttribute('aria-busy');
  document.title = 'TaoShield · 推理实测';
  $('#stamp').innerHTML = '<span class="lamp">历史实测</span>';
  view.innerHTML = '<h1>正在读取实测记录…</h1>';
  try {
    const batch = await loadTrial();
    if (seq !== sequence) return;
    $('#stamp').innerHTML += `<time>${date(batch.started, true)}　UTC+8</time>`;
    inferenceView(view, batch, { btn, title, esc, modal, date, note, short, icon });
    focusTitle();
  } catch {
    if (seq !== sequence) return;
    batchPromise = null;
    view.innerHTML = title('无法载入实测记录', btn('home', '返回检查', 'link', 'back')) +
      '<p>请确认本机服务与实测文件可用。</p>' + btn('retryBatch', '重新读取');
  }
}
actions.retryBatch = route;
window.addEventListener('hashchange', route);
route();
