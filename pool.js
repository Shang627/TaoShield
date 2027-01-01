'use strict';
function analyzer(){
 const sourceName=ui.frame==='watch'?'72-hour study · Opening snapshot':'PR #1 · Initial snapshot';
 return title('01　/　Pool Analyzer','Check a model pool','Paste a Chutes model string or choose a preset. The browser checks every pair against one recorded snapshot.')+
 `<div class="panel block">
 <div class="row"><h2>Pool configuration</h2>${dot('Offline replay')}</div>
 <div class="presets">${[['demo','Original PR'],['fixedPool','Repaired pool'],['watch','20-model catalog']].map(([k,t],i)=>button(k,t,'chip',`aria-pressed="${i===2?ui.frame==='watch':ui.frame==='pr'&&ui.ids[1]===(i?GLM:QWEN)&&ui.ids.length===2}"`)).join('')} ${ui.frame==='watch'?button('allPairs','Analyze all 20 →','link'):''}</div>
 <form id="poolForm"><label for="models">Chutes model string</label>
 <textarea id="models" spellcheck="false" rows="2" maxlength="6600">${esc(pack(ui.ids,ui.route))}</textarea>
 <div class="row"><small>Comma-separated IDs · Optional :latency or :throughput · Never paste secrets.</small>${button('choose','Select models +','link')}</div>
 <div class="formBar"><label>Maximum shared concentration (%) <input id="limit" type="number" min="0" step="1" max="100" required value="${ui.limit}"></label><button class="btn primary" type="submit">Analyze pool ${icon('arrow')}</button></div>
 <p role="alert" id="error"></p></form>
 <small>${sourceName}　·　${date(frame().utc)}</small></div>
 <div id="analysis" aria-live="polite">${analysis()}</div>`;
}
function choose(){
 const catalog=Object.keys(frame().models);
 let current;
 try{current=parse($('#models').value,frame().models)}catch{current={ids:[...ui.ids],strategy:ui.route}}
 const ordered=[...current.ids,...catalog.filter(n=>!current.ids.includes(n))];
 modal('Recorded model IDs',`<p>Choose at least two. Missing evidence stays unknown.</p>
 <div id="catalog">${ordered.map(n=>`<label class="choice"><input type="checkbox" value="${esc(n)}" ${current.ids.includes(n)?'checked':''}><span>${esc(n)}</span>${frame().models[n].error?dot('Unknown'):''}</label>`).join('')}</div>
 <div class="row">${button('selectAll','Select all','link')} ${button('clearAll','Clear','link')}${button('useModels','Use selection','btn primary',`data-strategy="${current.strategy}"`)}</div><div role="alert" id="choiceError"></div>`);
}
function analysis(){
 const f=frame(),{status,checks}=audit(f,ui.ids,ui.limit);
 const passed=checks.filter(p=>p.status==='Passed').length,unknown=checks.filter(p=>p.status==='Unknown').length;
 const isOriginal=ui.frame==='pr'&&ui.ids.length===2&&ui.ids[0]===INK&&ui.ids[1]===QWEN;
 const list=ui.only?checks.filter(p=>p.status!=='Passed'):checks;
 return `<section class="panel block"><div class="row"><h2>Dependency check</h2>${verdict(status)}</div>
 <div class="summary">${[['Route',ui.route],['Models',ui.ids.length],['Passed',passed+' / '+checks.length],['Blocked',checks.length-passed-unknown],['Unknown',unknown]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
 <div class="row"><h3>Pair results</h3>${checks.length>1?`<label class="check"><input type="checkbox" id="nonpass" ${ui.only?'checked':''}>Hide passing pairs</label>`:''}</div>
 <div class="results">${list.map(p=>`<div class="pair"><div><b>${pairName(p.x,p.y)}</b><small>${p.error|| (p.key? p.key+' · '+f.models[p.x].counts[p.key]+'/'+p.l+' and '+f.models[p.y].counts[p.key]+'/'+p.r:'No shared miner observed')}</small></div><strong>${p.pct===null?'—':pct(p.pct)}</strong>${verdict(p.status)}</div>`).join('')||'<p>All pairs passed.</p>'}</div>
 <p class="muted">This view checks miner overlap only. A shared sole identity always blocks. Open Benchmarks for task quality and cost.</p>
 ${isOriginal&&status==='Blocked'?`<div class="suggest"><div><h3>Replace Qwen with GLM 5.3 Flash</h3><p>90% → 0% shared. Estimated model cost rises from $0.000601 to $0.00118 per request, within the PR budget.</p></div>${button('repair','Apply & recheck','btn primary')}</div>`:''}
 <div class="actions">${button('simulate','Simulate miner exit '+icon('arrow'),'btn '+(isOriginal?'':'primary'),unknown?'disabled':'')}${button('copy','Copy model string','btn')}${button('download','Export results ↓','btn plain')}</div>
 ${unknown?'<p>Exclude models with missing or non-comparable evidence to run a simulation.</p>':''}
 </section>`;
}
function simulateBody(){
 const models=frame().models;
 const missing=ui.ids.filter(n=>models[n].error);
 if(missing.length||audit(frame(),ui.ids,ui.limit).status==='Unknown')return `<div class="panel block"><h2>Insufficient evidence</h2><p>Some observations are unavailable, incomplete or too far apart in time. Choose a pool with verified observations.</p>${button('editPool','Edit selection')}</div>`;
 const totals={};
 for(const n of ui.ids) for(const [key,v] of Object.entries(models[n].counts))totals[key]=(totals[key]||0)+v;
 const miners=Object.keys(totals).sort((a,b)=>totals[b]-totals[a]);
 if(!miners.includes(ui.miner))ui.miner=miners[0];
 const list=survivors(frame(),ui.ids,ui.miner),remaining=list.reduce((s,n)=>s+n.left,0),total=sum(totals);
 return `<div class="panel block"><div class="row"><h2>Remove one miner identity</h2>${dot(ui.removed?'Exit simulated':'Original distribution',ui.removed?'warn':'')}</div>
 <div class="formBar"><label>Miner identity<select id="miner">${miners.map(k=>`<option ${ui.miner===k?'selected':''} value="${k}">${k} · ${totals[k]} instances</option>`).join('')}</select></label>
 ${button('toggleExit',ui.removed?'Restore miner':'Simulate exit','btn '+(ui.removed?'':'primary'))}</div>
 <div class="bigstat"><strong>${ui.removed?remaining:total}<small> / ${total}</small></strong><span>instances remaining</span></div>
 ${list.map((s,i)=>`<div class="instance"><div class="row"><b>${esc(shorten(ui.ids[i]))}</b><small>${ui.removed?s.left:s.total} of ${s.total} visible</small></div>
 <div class="bar"><b style="width:${100*s.left/s.total}%"></b><b class="${ui.removed?'gone':'amberFill'}" style="width:${100*(s.total-s.left)/s.total}%"></b></div></div>`).join('')}
 <p class="muted">${ui.removed?'Striped segments show removed instances.':'Orange segments belong to the selected miner.'} Instance counts do not measure capacity, traffic share or outage probability.</p>
 <div class="row"><small>${date(frame().utc)}</small>${button('editPool','Change pool →','link')}</div></div>`;
}
function simulator(){
 const rows=timeline();
 return title('02　/　Failure Simulator','What survives a miner exit?','Remove a miner from the recorded pool. No real network traffic or miner state is changed.')+
 `<div class="presets">${button('simBefore','Simulate original PR','chip')}${button('simAfter','Simulate repaired pool','chip')}<a href="#benchmarks" class="link">Compare benchmarks →</a><a class="link" href="#failure">72h Failure Lab →</a></div>
 <div id="simulation" aria-live="polite">${simulateBody()}</div><section class="panel block"><div class="row"><h2>24-hour historical comparison</h2>${dot('Separate study')}</div>
 <p>Each hour, remove Inkling’s largest miner from both pairs. Count snapshots where neither model has a visible instance left.</p>
 <div class="split">${[QWEN,GLM].map((n,i)=>`<div class="miniCard"><b>${pairName(INK,n)}</b><div class="bigstat"><strong class="${i?'mint':'orange'}">${rows.filter(r=>r[i?'afterLoss':'beforeLoss']).length} <small>/ 21</small></strong><span>full losses</span></div>
 <div class="ticks">${rows.map((r,j)=>`<i title="${r.utc}" class="${!r.valid?'':r[i?'afterLoss':'beforeLoss']?'amberFill':'greenFill'}"></i>`).join('')}</div></div>`).join('')}</div>
 <p>Orange marks zero remaining instances. Green marks at least one survivor. Four gray samples lacked comparable evidence.</p>
 <label>Inspect hour <input type="range" min="0" max="24" value="11" id="hour"></label><div id="hourly" aria-live="polite">${hourly(11)}</div>
 <small>25 planned observations · Dec 26–27, 2026 UTC. Consecutive observations can describe the same condition.</small></section>`;
}
function hourly(i){
 const r=timeline()[i];
 return `<p class="mono">${date(r.utc)}　·　${r.valid?'Shared concentration　Qwen '+pct(r.prior)+'　/　GLM '+pct(r.after):'Excluded · incomplete comparison'}</p>`;
}
const refreshAnalysis=()=>$('#analysis').innerHTML=analysis();
const refreshSim=()=>$('#simulation').innerHTML=simulateBody();
Object.assign(actions,{
 allPairs:()=>{setPool('watch',Object.keys(D.watch.models));draw();$('#analysis').scrollIntoView({block:'nearest'})},
 simBefore:()=>{setPool('pr',[INK,QWEN]);ui.removed=true;draw()},
 simAfter:()=>{setPool('pr',[INK,GLM]);ui.removed=true;draw()},
 fixedPool:()=>{setPool('pr',[INK,GLM]);draw()},
 watch:()=>{setPool('watch',[INK,QWEN]);draw()},
 repair:()=>{ui.ids=[INK,GLM];ui.miner=null;ui.removed=false;main.innerHTML=analyzer();$('#analysis').scrollIntoView({block:'nearest'});notify('Rechecked against the same snapshot. No live changes.')},
 choose, selectAll:()=>document.querySelectorAll('#catalog input').forEach(n=>n.checked=true),
 clearAll:()=>document.querySelectorAll('#catalog input').forEach(n=>n.checked=false),
 useModels:b=>{const ids=Array.from(document.querySelectorAll('#catalog input:checked'),n=>n.value);if(ids.length<2){$('#choiceError').textContent='Select at least two models.';return}$('#models').value=pack(ids,b.dataset.strategy);$('#info').close();$('#poolForm').requestSubmit()},
 download:()=>exportFile({source:ui.frame,capturedAt:frame().utc,scope:'miner overlap only',model:pack(ui.ids,ui.route),maxSharedPct:ui.limit,...audit(frame(),ui.ids,ui.limit)},'taoshield-pool.json'),
 toggleExit:()=>{ui.removed=!ui.removed;refreshSim()},
});
main.addEventListener('submit',e=>{
 e.preventDefault();if(e.target.id!=='poolForm')return;
 try{
 const {ids,strategy}=parse($('#models').value,frame().models);
 Object.assign(ui,{ids,route:strategy,limit:Number($('#limit').value),only:false,miner:null,removed:false});
 $('#error').textContent='';refreshAnalysis();$('#analysis').scrollIntoView({block:'nearest'});
 }catch(err){$('#error').textContent=err.message;$('#analysis').innerHTML=''}
});
main.addEventListener('input',e=>{
 if(e.target.id==='hour')$('#hourly').innerHTML=hourly(+e.target.value);
 if(['limit','models'].includes(e.target.id)){$('#analysis').innerHTML='<p>Run the check to update these results.</p>';$('#error').textContent=''}
});
main.addEventListener('change',e=>{
 if(e.target.id==='miner'){ui.miner=e.target.value;refreshSim()}
 if(e.target.id==='nonpass'){ui.only=e.target.checked;refreshAnalysis()}
});
