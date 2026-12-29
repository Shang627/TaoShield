const status = {
  pass: '按时正确', wrong: '字段错误', late: '正确但超时', timeout: '请求超时',
  invalid_json: '无效 JSON', invalid_schema: '结构错误', error: '响应异常',
};
const seconds = (ms) => ms == null ? '—' : (Math.round(ms / 10) / 100).toFixed(2) + ' s';
const displayName = (m) => m.name.split('/').at(-1)
  .replace(/-TEE$/, '').replace('-UNCENSORED', '').replace('-A4B-it', '')
  .replace('gemma-4-', 'Gemma 4 ').replace('Qwen3.5-', 'Qwen 3.5 ').replace('GLM-5.3-Flash', 'GLM 5.3 Flash');
const label = (r) => r.finish === 'length' ? '输出截断' : status[r.verdict];
const tone = (r) => r.verdict === 'pass' ? 'pass' : r.verdict === 'late' ? 'late' : 'fail';
const mark = { pass: '✓', late: '◷', fail: '×' };

export function inferenceView(view, batch, { btn, title, esc, modal, date, note, short, icon }) {
  const { models, cases, snapshot, settings, requests } = batch;
  const names = models.map(m => esc(displayName(m)));
  const passed = models.reduce((n, m) => n + m.passed, 0);
  const failures = cases.filter(t => t.results.some(r => r.verdict !== 'pass'));
  const limit = batch.deadline_ms / 1000;
  const pct = (100 * passed / requests).toFixed(1);
  const costs = m => '$' + esc(m.metered_usd);
  const stat = (caption, value, hint) =>
    `<div class="trialStat"><small>${caption}</small><strong>${value}</strong><small>${hint}</small></div>`;
  const overview = `<section class="card trialStats" aria-label="实测概览">
    <div class="trialScore"><svg viewBox="0 0 42 42" aria-hidden="true">
      <circle cx="21" cy="21" r="17" stroke="#dcebe9"/>
      <circle cx="21" cy="21" r="17" stroke="currentColor" pathLength="100" stroke-dasharray="${pct} 100" transform="rotate(-90 21 21)"/></svg>
      ${stat(limit + ' 秒内正确率', pct + '%', passed + ' / ' + requests + ' 次合格')}</div>
    ${stat('真实推理', requests + ' 次', cases.length + ' 条工单 × ' + models.length + ' 款模型')}
    ${stat('平台计费', costs(batch), 'Chutes 用量页 · 美元')}
    ${stat('未合格', (requests - passed) + ' 次', '涉及 ' + failures.length + ' 条工单')}
  </section>`;

  const comparison = `<section class="card trialCompare">
    <div class="row sectionHead"><h2>备用模型对比</h2>
      <button class="link" data-trial="rules">${icon('info')}测试方法</button></div>
    <div class="trialRow trialHead"><span>模型</span><span>按时正确</span><span>中位耗时</span><span>P95 耗时</span><span>计费（30 次）</span><span>与主模型重合的实例</span></div>
    ${models.map((m,i) => `<div class="trialRow">
      <button class="link" data-trial="model" data-index="${i}" title="${esc(m.name)}">${names[i]} ${icon('link')}</button>
      <span data-label="按时正确"><b>${m.passed} / ${m.requests}</b></span>
      <span data-label="中位耗时">${seconds(m.median_ms)}</span>
      <span data-label="P95 耗时">${seconds(m.p95_ms)}</span>
      <span data-label="计费合计">${costs(m)}</span>
      <span data-label="与主模型重合的实例" class="trialOverlap"><svg viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">
        <rect width="100" height="8" fill="#dce9e9"/><rect width="${m.shared * 100 / m.total}" height="8" fill="${m.shared === m.total ? '#c34139' : '#c78115'}"/></svg>
        <b class="${m.shared === 0 ? 'ok' : ''}">${m.shared} / ${m.total}</b></span>
      </div>`).join('')}
    <div class="trialContext">${note(`重合数取自 ${date(snapshot.at, true)}（UTC+8）实测前快照，按与主模型 ${short(snapshot.primary)} 共享 hotkey 的实例计。主模型未参与答题。`)}
      <button class="link" data-trial="policy">查看预算与依赖 →</button></div>
  </section>`;

  const grid = `<section class="card trialMatrix">
    <div class="row sectionHead"><h2>逐题对照</h2>
      <div class="segment" role="group" aria-label="选择工单范围">
        <button data-trial="all" aria-pressed="true">全部 ${cases.length} 题</button>
        <button data-trial="issues" aria-pressed="false">仅异常 ${failures.length} 题</button>
      </div></div>
    <div class="trialGrid"></div>
    <div class="trialLegend"><span><i class="pass">✓</i>按时正确</span><span><i class="late">◷</i>正确但超时</span><span><i class="fail">×</i>错误或截断</span><small>选择任一格，对照三款模型的回复</small></div>
    <div class="track trialList"></div>
  </section>`;

  view.innerHTML = title('推理实测', btn('home', '返回检查', 'link', 'back') +
    btn('trialCheck', '复盘发布策略', '', 'chart') +
    `<a class="trialDownload" href="/inference.json" download="TaoShield-inference.json">${icon('export')}下载实测数据</a>`) +
    `<div id="trial">${overview}${comparison}${grid}
    ${note(`中英文模拟客服工单，真实调用 Chutes。每题每模型仅一次，${limit} 秒内三个字段全部正确才合格。本批次不会随当前检查配置变化。`)}</div>`;
  const root = view.querySelector('#trial');

  function draw(onlyIssues) {
    const selected = onlyIssues ? failures : cases;
    root.querySelectorAll('.segment button').forEach(b =>
      b.setAttribute('aria-pressed', String(onlyIssues === (b.dataset.trial === 'issues'))));
    root.querySelector('.trialGrid').innerHTML = `<div class="trialLine"><small>工单</small>
      ${selected.map(t => `<small>${esc(t.id.slice(1))}</small>`).join('')}</div>` +
      names.map((name,i) => `<div class="trialLine"><strong>${name}</strong>${selected.map(t => {
        const r = t.results[i];
        const desc = `${esc(t.id)} · ${name} · ${label(r)} · ${seconds(r.elapsed_ms)}`;
        return `<button class="${tone(r)}" data-trial="case" data-id="${esc(t.id)}" aria-label="${desc}" title="${desc}">${mark[tone(r)]}</button>`;
      }).join('')}</div>`).join('');
    root.querySelector('.trialList').innerHTML = `<h3>待复核工单</h3>` + failures.map(t =>
      `<button data-trial="case" data-id="${esc(t.id)}"><b>${esc(t.id)}</b><span>${esc(t.text)}</span>
      <small>${t.results.filter(r=>r.verdict!=='pass').map(r=>names[r.index]+' · '+label(r)).join('　')}</small>${icon('link')}</button>`).join('');
  }

  function inspect(t) {
    const expected = t.expected;
    modal('工单 ' + t.id, `<p>${esc(t.text)}</p><h3>标准答案</h3><pre>${esc(JSON.stringify(expected, null, 2))}</pre>` +
      t.results.map(r => {
        let why = '';
        if (r.verdict === 'wrong') {
          const obj = JSON.parse(r.text);
          why = Object.keys(expected).filter(k => obj[k] !== expected[k])
            .map(k => `${k} 应为 ${JSON.stringify(expected[k])}，返回 ${JSON.stringify(obj[k])}`).join('。');
        } else if (r.finish === 'length') why = `已用完 ${settings.max_tokens} 个输出 token。`;
        else if (r.verdict === 'late') why = `答案正确，超出 ${limit} 秒时限。`;
        return `<div class="entry"><div class="actions"><b>${names[r.index]}</b>
          <span class="tag ${tone(r) === 'fail' ? 'single' : tone(r) === 'late' ? 'partial' : ''}">${label(r)}</span>${seconds(r.elapsed_ms)}</div>
          ${why ? `<p class="bad">${esc(why)}</p>` : ''}
          <pre>${esc(r.text || '未返回正文')}</pre><small>首段正文 ${seconds(r.ttft_ms)}　·　输入 ${r.prompt_tokens} / 输出 ${r.completion_tokens} token</small></div>`;
      }).join(''));
  }

  function modelInfo(i) {
    const m = models[i];
    const failed = cases.filter(t => t.results[i].verdict !== 'pass');
    modal(names[i], `<code>${esc(m.name)}</code><h3>平台用量</h3>
      <p>${m.requests} 次请求，共 ${costs(m)}。输入 ${m.prompt_tokens} token，其中缓存 ${m.cached_input}，输出 ${m.completion_tokens} token。</p>
      <h3>实测前的可见依赖</h3><p>${m.total} 个可见实例中，${m.shared} 个与主模型共用矿工身份。模拟移除这些身份后剩余 ${m.total-m.shared} 个实例。</p>
      <h3>未合格的请求</h3>${failed.map(t => `<p>${esc(t.id)}　${label(t.results[i])}　${seconds(t.results[i].elapsed_ms)}</p>`).join('') || '无'}`);
  }

  function policy() {
    const { usage, budget_usd } = snapshot;
    modal('实测前的预算与依赖', `<p>主模型 ${esc(short(snapshot.primary))}。快照按每次输入 ${usage.input}、输出 ${usage.output} token 估价，单次预算 $${esc(budget_usd)}。页面上的平台计费则是每款模型整批请求的总额。</p>` +
      models.map((m,i) => `<div class="entry"><b>${names[i]}</b><p>目录估价 $${esc(m.scenario_usd)} / 次　·　${+m.scenario_usd > +budget_usd ? '超出预算' : '预算内'}</p>
        <small>模拟移除主模型的矿工身份后，剩余 ${m.total - m.shared} / ${m.total} 个实例。</small></div>`).join('') +
      note('模拟仅按公开 hotkey 统计。身份不同也可能共享机房或硬件，本次没有验证真实故障切换。'));
  }

  const handlers = {
    all: () => draw(false), issues: () => draw(true),
    case: el => inspect(cases.find(t => t.id === el.dataset.id)),
    model: el => modelInfo(+el.dataset.index), policy,
    rules: () => modal('测试方法', `<p>${date(batch.started,true)} 至 ${date(batch.ended)}（UTC+8），使用相同系统提示，按固定种子打乱工单，并平衡三款模型的调用顺序。串行执行，不重试。</p>
      <p>温度 ${settings.temperature}，JSON 模式，请求关闭思考，最多输出 ${settings.max_tokens} 个 token。总耗时包含网络时间。P95 取每组 30 次耗时升序第 29 项。</p>
      <p>${limit} 秒内正常结束且分类、订单号和紧急程度全部符合预设答案才合格。每款模型只有 30 个样本，无法据此判断长期表现。</p>
      <p>计费来自 Chutes Usage 页面，按模型汇总，精确到页面显示的美元小数位。没有逐次实付数据。</p><h3>系统提示</h3><p>${esc(settings.prompt)}</p>`),
  };
  root.addEventListener('click', e => {
    const el = e.target.closest('[data-trial]');
    if (el) handlers[el.dataset.trial](el);
  });
  draw(false);
}
