/** The UI renders server decisions. It never reimplements the gate. */
export function releaseUI({ esc, btn, icon, short, note, date }) {
  const money = n => n == null ? '未知' : '$' + esc(n);
  const percent = value => value == null ? '未知' : Number(value.toFixed(2)) + '%';
  const state = ['通过', '阻断', '证据不足'];
  const color = ['distinct','single','unknown'];
  const model = m => esc(short(m).replace('GLM Flash', 'GLM 5.3 Flash').replace('gemma-4-26B-A4B-it', 'Gemma 4 26B'));
  const metric = (caption, value) => `<div class="gateMetric"><small>${caption}</small><b>${value}</b></div>`;
  const reasons = items => items.map(x => esc(x.message)).join(' · ');

  function panel(data) {
    const a = data.analysis, p = data.config.policy, c = a.dependency.concentration;
    const strict = p.mode === 'strict', trial = p.benchmark !== 'off';
    const hot = c?.hotkey;
    const details = hot ? `同一身份 …${esc(hot.slice(-6))} · 主 ${c.primary}/${c.primary_total}，备 ${c.backup}/${c.backup_total}`
      : c ? '两侧未见相同矿工身份' : '缺少有效的主备映射';
    const blocked = a.decision.exit_code !== 0;
    const compare = a.comparison;
    const all = [a.backup,...a.candidates,...a.rejected];
    const cols = compare ? [['当前备用',compare.current],['最低价兼容',compare.cheapest],['低共同依赖',compare.low_common]] : [];
    function column([name, point], idx) {
      if (!point) return `<div class="gateColumn"><small>${name}</small><p>无可比候选</p></div>`;
      const row = all.find(m => m.name === point.name);
      const code = idx ? row.exit_code : a.decision.exit_code;
      const m = row.trial;
      const width = row.risk.pct;
      const info = idx ? row.issues : a.decision.reasons;
      return `<div class="gateColumn">
        <div class="gateHead"><small>${name}</small><span class="tag ${color[code]}">${state[code]}</span></div>
        <h3 title="${esc(row.name)}">${model(row.name)}</h3>
        <div class="gateLine"><small>共同集中度</small><strong>${percent(width)}</strong></div>
        <svg class="gateBar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">
          <rect width="100" height="6" fill="#dcebe8"/><rect width="${width}" height="6" fill="${width===100?'#bf4542':width>p.max_common_pct?'#c78623':'#008172'}"/></svg>
        <div class="gateLine"><small>模拟后剩余</small><b>${point.remaining}/${row.total} 实例 · ${point.identities_left} 身份</b></div>
        <div class="gateLine"><small>目录估价 / 次</small><b>${money(row.cost)}</b></div>
        ${m.error ? `<div class="trialMissing">${esc(m.error)}</div>` : `<div class="gateMeasured">
          <div class="gateLine"><small>按时正确 · P95</small><b>${m.passed}/${m.n} · ${m.p95_ms} ms</b></div>
          <div class="gateLine"><small>实测均费 / 次</small><b>≈ ${money(m.avg_usd)}</b></div></div>`}
        <p class="gateWhy ${code===2?'muted':code?'bad':'ok'}">${reasons(info) || (strict ? '符合当前严格策略' : idx ? '符合标准候选条件' : '未触发默认阻断条件')}</p>
      </div>`;
    }
    const fix = a.suggestion;
    const fixTitle = fix ? '建议替换为 ' + model(fix.backup) : !blocked ? '保留当前备用' :
      a.decision.exit_code === 2 ? '需要补充证据' : a.candidates.length ? '请先修复主模型能力' : '当前策略下无合格替代';
    const budgetOnly=a.rejected.filter(m=>m.issues.length===1 && m.issues[0].code==='budget')
      .sort((x,y)=>Number(x.cost)-Number(y.cost))[0];
    const explainBudget = budgetOnly && blocked && !fix && a.primary.capabilities.state==='pass' && !a.candidates.length;
    const fixHint = fix ? '沿用预算 ' + money(fix.budget_usd) + ' / 次，保留原备用作为候选。' :
      !blocked ? '本次检查通过，无需替换。' : !compare ? '请补齐主备快照后重新检查。' :
      explainBudget ? model(budgetOnly.name) + ' 仅超出目录预算。如能接受每次 ' + money(budgetOnly.cost) + '，可手动调整预算后复查。' :
      '查看排除原因，调整候选池或显式修改策略后复查。系统不会自动放宽门槛。';
    return `<section class="card gate">
      <div class="gateHead"><div class="actions"><h2>发布策略</h2><span class="tag ${strict?'distinct':'unknown'}">${strict?'严格检查':'标准检查'}</span></div>
        <div class="actions">${btn('highRisk','高集中样例','link')}${btn('trialCheck','90 次实测复盘','link')}${btn('policy','调整策略','','edit')}</div></div>
      <div class="gateSummary">
        ${metric('共同集中度',percent(c?.pct))}${metric('集中度上限',strict?p.max_common_pct+'%':'仅阻断共用唯一身份')}
        ${metric(strict?'备用预算 / 次':'候选预算 / 次',money(a.budget_usd))}
        ${metric('工单实测',trial?'已纳入判定':'仅供参考')}
      </div>
      <small>${details}　·　对每个共享身份取两侧实例占比的较小值，再取最大值。</small>
      ${trial ? `<p class="gateLimits">10 秒内正确率 ≥ ${p.min_pass_pct}%　·　P95 ≤ ${p.max_p95_ms} ms　·　实测均费 ${p.max_avg_usd==null?'不限':'≤ '+money(p.max_avg_usd)}　·　有效期 ${p.max_age_hours} 小时</p>`:''}
      ${compare ? `<div class="gateChoices">${cols.map(column).join('')}</div>
      ${note(`统一模拟移除 …${compare.hotkey.slice(-6)}。低价与低共同依赖方案仅用于对照，可能重合或被排除。实例数不能代表可用容量。`)}` : ''}
      <div class="gateNext"><div><strong>${fixTitle}</strong><p>${fixHint}</p></div>
        ${fix ? btn('proposal','查看修改建议','primary','link') : explainBudget ? btn('policy','复核预算','','edit') : blocked ? btn('edit','编辑配置','','edit') : btn('export','导出证据包','link','export')}</div>
      <div class="gateFoot">${data.mode==='live'?'实时公开快照':'离线复盘，不能代替发布前实时检查'}　·　目录 ${date(data.catalog.captured_at,true)} UTC+8　·　输入 ${data.config.usage.input} / 输出 ${data.config.usage.output} token</div>
    </section>`;
  }

  function fields(cfg, budget) {
    const p=cfg.policy;
    const field=(label,id,value,min,max,step='1',optional=false)=>
      `<label>${label}<input id="${id}" type="number" step="${step}" min="${min}" ${max?'max="'+max+'"':''} ${optional?'placeholder="不限"':'required'} value="${esc(value)}"></label>`;
    return `<fieldset class="gateFields"><legend>发布策略</legend>
      <label>检查模式<select id="gateMode"><option value="standard">标准 · 保留原有提醒</option><option value="strict" ${p.mode==='strict'?'selected':''}>严格 · 同时约束备用与候选</option></select></label>
      <label>目录预算（美元 / 次）<input id="budget" type="number" min="0" step="any" placeholder="按备用估价" value="${esc(cfg.budget_usd ?? budget)}"></label>
      <small>已填入当前预算。留空会根据所选备用重新估价。</small>
      <div id="gateStrict">
        ${field('共同集中度上限（%）','gatePct',p.max_common_pct,0,100)}
        <small>0 表示不允许共享。即使上限为 100%，共用唯一身份也会阻断。</small>
        <label class="check"><input type="checkbox" id="gateTrial" ${p.benchmark==='tickets-v1'?'checked':''}>启用工单验收（动态路由检查每个成员）</label>
        <div id="gateMetrics">
          ${field('最低按时正确率（%）','gateMin',p.min_pass_pct,0,100)}
          ${field('P95 上限（ms）','gateLatency',p.max_p95_ms,1,3600000)}
          ${field('实测均费上限（美元 / 次）','gateCost',p.max_avg_usd,0,null,'any',true)}
          ${field('实测有效期（小时）','gateAge',p.max_age_hours,1,8760)}
          <small>仅适用于本次文本工单任务。缺测、过期、未来数据或版本不匹配时，不能通过。费用使用平台汇总金额的均值。</small>
        </div>
      </div>
      <small id="gateStandard">标准模式仅在候选筛选时检查预算与原主备身份交集。在用备用部分重合时提醒。</small>
    </fieldset>`;
  }
  function bind(form) {
    const get=id=>form.querySelector('#'+id);
    function toggle(){
      const strict=get('gateMode').value==='strict';
      get('gateStandard').hidden=strict;
      for(const [id,enabled] of [['gateStrict',strict],['gateMetrics',strict && get('gateTrial').checked]]){
        get(id).hidden=!enabled;
        get(id).querySelectorAll('input').forEach(el=>el.disabled=!enabled);
      }
    }
    get('gateMode').onchange=get('gateTrial').onchange=toggle;
    toggle();
  }
  function read(form){
    const val=id=>form.querySelector('#'+id).value;
    const mode=val('gateMode'), on=mode==='strict' && form.querySelector('#gateTrial').checked;
    return {budget_usd:val('budget')||null,policy:{mode,
      ...(mode==='strict'?{max_common_pct:+val('gatePct')}:{}),
      ...(on?{benchmark:'tickets-v1',min_pass_pct:+val('gateMin'),max_p95_ms:+val('gateLatency'),
        max_avg_usd:val('gateCost')||null,max_age_hours:+val('gateAge')}:{})}};
  }
  function proposal(data){
    const fix=data.analysis.suggestion;
    return `<h3>只替换备用模型</h3>
      <p class="bad">− ${esc(data.config.backup)}</p><p class="ok">+ ${esc(fix.backup)}</p>
      <p>预算固定为 ${money(fix.budget_usd)} / 次。主模型、任务、用量和检查策略不变。原备用移入候选池。</p>
      ${note('复查使用同一时点的本地证据。导出仅生成 TaoShield 配置，不会修改线上模型池。')}
      <details><summary>完整配置 JSON</summary><pre>${esc(JSON.stringify(fix,null,2))}</pre></details>
      <div class="actions">${btn('adopt','使用建议并复查','primary','run')}${btn('saveFix','下载配置','','export')}${btn('copyFix','复制 JSON','link')}</div>`;
  }
  return {panel,fields,bind,read,proposal};
}
