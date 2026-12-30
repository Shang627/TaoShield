export const poolDemo = {
  model: 'thinkingmachines/Inkling-2-Mini-TEE,sn120/SN120-I-9B-TEE,Qwen/Qwen3.5-27B-TEE:latency',
  candidates: ['dealignai/GLM-5.3-Flash-UNCENSORED-TEE'],
  budget_usd: '0.00118',
  policy: {mode:'strict',max_common_pct:0},
};

export function poolUI({esc,btn,note,title,icon,short,release,modal,check,view,focusTitle}){
  const strategies={ordered:'按顺序与可用容量',latency:'首个 token 延迟优先',throughput:'输出速度优先'};
  const colors=['distinct','single','unknown'], results=['通过','阻断','证据不足'];
  const badge=n=>`<span class="tag ${colors[n]}">${results[n]}</span>`;
  const name=m=>esc(short(m).replace('GLM Flash','GLM 5.3 Flash'));
  const control=()=>btn('poolDemo','三模型样例','link','box');
  const toNative=(cfg,model)=>({model,candidates:cfg.candidates,task:cfg.task,usage:cfg.usage,
    policy:cfg.policy,budget_usd:cfg.budget_usd});

  function edit(data){
    const cfg=data.config, pool=data.analysis.pool;
    const model=pool?.model || [cfg.primary,cfg.backup].join(',');
    const settings={...cfg,policy:{...cfg.policy,mode:pool?cfg.policy.mode:'strict'}};
    view.innerHTML=title('检查 Chutes 模型池',control()+btn('home','返回结果','link','back'))+
      `<form class="card nativeForm" id="nativeForm">
      <div class="row sectionHead"><h2>原生 model 字段</h2><span class="tag">SN64 · Chutes</span></div>
      <label for="nativeModel">模型池字符串</label>
      <textarea id="nativeModel" required rows="3" spellcheck="false" maxlength="6600">${esc(model)}</textarea>
      <small>用英文逗号分隔 2–20 个完整模型 ID。可在末尾加 :latency 或 :throughput。请先展开账户别名，勿粘贴密钥或消息正文。</small>
      <label for="nativeExtra">池外候选（每行一个，选填）</label>
      <textarea id="nativeExtra" rows="3" spellcheck="false">${esc(pool?cfg.candidates.join('\n'):'')}</textarea>
      <small>池成员和候选合计最多 20 个。沿用当前任务要求，按 ${cfg.usage.input} 输入 / ${cfg.usage.output} 输出 token 估价。</small>
      ${release.fields(settings,data.analysis.budget_usd)}
      <label>证据来源<select id="poolSource"><option value="offline">当前快照 · 离线复查</option>
        <option value="live">实时采集 · 只读公开接口</option></select></label>
      <p class="note">${icon('info')}动态路由不保证出场顺序，严格模式检查每个可能服务的成员。离线证据只覆盖当前目录。</p>
      <div id="formError" role="alert" class="bad"></div>
      <div class="row track"><small id="dirty">无需 API 密钥，不调用推理。</small><button class="primary" id="nativeRun">检查整个模型池</button></div></form>`;
    const form=view.querySelector('#nativeForm');
    release.bind(form);
    form.onsubmit=async e=>{
      e.preventDefault();
      const field=id=>form.querySelector('#'+id).value.trim();
      const config={...toNative(cfg,field('nativeModel')),...release.read(form),
        candidates:field('nativeExtra').split(/\r?\n/).map(s=>s.trim()).filter(Boolean)};
      const mode=field('poolSource');
      form.querySelector('#nativeRun').disabled=true;
      form.querySelector('#formError').textContent='';
      await check({mode,config,...(mode==='offline'?{base_id:data.check_id}:{})});
      if(form.isConnected){
        form.querySelector('#nativeRun').disabled=false;
        form.querySelector('#formError').textContent=document.querySelector('#messages').textContent;
      }
    };
    focusTitle();
  }

  function quality(p,policy){
    if(!p.quality) return '';
    const rows=p.quality.map(q=>{
      const m=q.metrics;
      const measured=m.error?`<p class="bad">${esc(m.error)}</p>`:
        `<div class="gateLine"><small>10 秒内答对</small><b>${m.passed} / ${m.n} · ${(100*m.passed/m.n).toFixed(1)}%</b></div>
        <div class="gateLine"><small>P95 总延迟</small><b>${m.p95_ms} ms</b></div>
        <div class="gateLine"><small>实测均费 / 次</small><b>≈ $${esc(m.avg_usd)}</b></div>
        <small>实测截至 ${esc(m.end.slice(0,16).replace('T',' '))} UTC</small>
        ${q.issues.map(i=>`<p class="bad">${esc(i.message)}</p>`).join('')}`;
      return `<article class="gateColumn"><div class="gateHead"><h3>${name(q.name)}</h3>${badge(q.exit_code)}</div>${measured}</article>`;
    }).join('');
    return `<section class="card">
      <div class="poolHeader"><h2>工单推理实测验收</h2><small>tickets-v1 · 每款 30 条模拟工单</small></div>
      <p class="gateLimits">按时正确率 ≥ ${policy.min_pass_pct}%　·　P95 ≤ ${policy.max_p95_ms} ms　·　均费 ${policy.max_avg_usd===null?'不限':'≤ $'+esc(policy.max_avg_usd)}　·　有效期 ${policy.max_age_hours} 小时</p>
      <div class="qualityGrid">${rows}</div>
      <small>${p.strategy==='ordered'?'按序模式只验收备用成员。':'动态路由逐个验收所有成员。'}按快照时间核对版本。使用记录的真实推理结果，未发起新请求。</small>
    </section>`;
  }

  function panel(data){
    const a=data.analysis, p=a.pool, cfg=data.config, code=a.decision.exit_code;
    const reasons=pair=>pair.reasons.map(i=>esc(i.message)).join(' · ');
    const pairRow=pair=>{
      const c=pair.concentration;
      const desc=c?.hotkey ? `…${esc(c.hotkey.slice(-6))} · ${c.primary}/${c.primary_total} 与 ${c.backup}/${c.backup_total}`
        : c?'未见共享身份':'证据不足';
      return `<div class="poolPair" data-ok="${!pair.exit_code}">
        <div><b title="${esc(pair.left)}">${name(pair.left)}</b> <span>×</span> <b title="${esc(pair.right)}">${name(pair.right)}</b></div>
        <strong>${c?Number(c.pct.toFixed(2))+'%':'—'}</strong><small>${desc}</small>${badge(pair.exit_code)}
        ${pair.reasons.length?`<small class="pairReason">${reasons(pair)}</small>`:''}</div>`;
    };
    const n=p.pairs.length, fail=p.blocked+p.unknown;
    const info=cfg.policy.mode==='strict' ? `集中度上限 ${cfg.policy.max_common_pct}% · 目录预算 ${a.budget_usd==null?'未知':'$'+esc(a.budget_usd)} / 次`:'标准检查 · 部分重合只提醒';
    const change=p.change;
    return title('Chutes 模型池',btn('sample','主备检查','link','back')+control()+btn('native','编辑模型池','','edit'))+
      `<section class="card poolOverview">
        <div class="poolHeader"><div class="actions">${badge(code)}<h2>${code===2?'无法验证整个模型池':code?'当前配置触发阻断条件':'所有组合通过检查'}</h2></div>
          ${btn('policy','调整策略','link','edit')}</div>
        <div class="nativeValue"><code>${esc(p.model)}</code>${btn('copyPool','复制 model','link')}</div>
        <div class="gateSummary">
        ${[['路由策略',strategies[p.strategy]],['池成员',p.members.length+' 个'],['通过组合',(n-fail)+' / '+n],['阻断 / 未知',p.blocked+' / '+p.unknown]].map(([k,v])=>`<div class="gateMetric"><small>${k}</small><b>${v}</b></div>`).join('')}
        </div><small>${info}　·　${cfg.policy.benchmark==='off'?'不使用实测门槛':'已启用工单验收'}　·　退出码 ${code}</small>
      </section>
      ${quality(p,cfg.policy)}
      <section class="card">
        <div class="poolHeader sectionHead"><h2>逐对检查</h2>${fail&&n>1?'<label class="check"><input type="checkbox" id="onlyRisk">只看未通过</label>':''}</div>
        <div class="poolPair poolHeading"><span>模型组合</span><span>共同集中度</span><span>同一矿工占双方的实例数</span><span>判定</span></div>
        <div class="poolRows">${[...p.pairs].sort((x,y)=>y.exit_code-x.exit_code).map(pairRow).join('')}</div>
        <div class="gateNext"><div><strong>${change?'建议替换第 '+change.position+' 个成员':code?'暂无可验证的单项替换':'保留当前模型池'}</strong>
        <p>${change?name(change.old)+' → '+name(change.new)+' · 替换后所有组合均通过同一快照复查。':code?'检查证据和池外候选。只建议保留首项且能通过整池复查的单项替换。':'可导出配置并用 GitHub Actions 读取实时证据。'}</p></div>
        ${change?btn('proposal','查看修改建议','primary','link'):btn('native','编辑成员','','edit')}</div>
      </section>
      <section class="card"><div class="poolHeader"><div><h2>GitHub Actions</h2><p class="muted">将当前配置保存为 chutes.json。发布检查要求严格模式，并重新采集公开数据。</p></div>
      <div class="actions">${btn('ciHelp','接入说明','link','info')}${btn('downloadPool','下载配置','','export')}</div></div>
      <div class="track">${note(data.mode==='live'?'本次已读取公开接口，实际路由由 Chutes 决定。':'当前为离线复盘，不能作为实时发布许可。')}</div></section>
      <div class="row"><small>身份重合反映可见实例分布，不能推断流量、物理隔离或切换成功率。</small>${btn('export','导出证据包','link','export')}</div>`;
  }

  function proposal(data){
    const fix=data.analysis.suggestion, c=data.analysis.pool.change;
    return `<h3>替换第 ${c.position} 个成员</h3><p class="bad">− ${esc(c.old)}</p><p class="ok">+ ${esc(c.new)}</p>
      <code>${esc(fix.model)}</code><p>其余成员顺序与路由后缀不变。移出的模型转为候选，目录预算固定为 $${esc(fix.budget_usd)} / 次。</p>
      ${note('仅复查本地证据，不会修改 Chutes 账户或提交到 GitHub。')}
      <div class="actions">${btn('adopt','使用建议并复查','primary','run')}${btn('saveFix','下载配置','','export')}${btn('copyFixedPool','复制 model','link')}</div>`;
  }

  function download(data){
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(toNative(data.config,data.analysis.pool.model),null,2)],{type:'application/json'}));
    a.download='chutes.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  function help(){
    modal('接入 GitHub Actions',`<h3>1. 保存检查配置</h3><p>选择严格模式，下载配置到仓库根目录的 chutes.json。不要在文件中填写密钥。</p>
    <h3>2. 启用工作流</h3><p>源码包包含 action.yml 与 .github/workflows/taoshield.yml。保留工具源码与 pyproject.toml，提交至启用 Actions 的仓库。</p>
    <h3>3. 验证结果</h3><p>在 PR 中查看 Live Chutes pool gate 和证据附件。只有实时任务通过才允许发布。在仓库规则中将此任务设为必需检查。</p>
    <pre>python -m taoshield.ci --config chutes.json --mode live --out audit-new</pre>
    ${note('0 通过，1 策略阻断，2 证据不足或配置无效。后两种情况都会让发布检查失败。')}`);
  }
  return {edit,panel,proposal,download,help};
}
