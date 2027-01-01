'use strict';
// Only these two series and aggregate pair counts are published.
const matrixData = STUDY.report, modelIDs = matrixData.models;
const reportPairs = [];
const cells = Array.from({length:modelIDs.length},()=>[]);
const rate = (a,b) => b ? 100*a/b : null;
for(let i=0;i<modelIDs.length;i++){
 for(let j=i+1;j<modelIDs.length;j++){
  const index=reportPairs.length;
  const [valid,shared,high,run]=matrixData.counts[index];
  const p={index,i,j,valid,shared,high,run,coverage:rate(valid,series.length),overlap:rate(shared,valid),severe:rate(high,valid)};
  cells[i][j]=cells[j][i]=p;
  reportPairs.push(p);
 }
}
const ranked = reportPairs.filter(p=>p.coverage>=80 && p.high).sort((a,b)=>b.severe-a.severe || b.run-a.run || b.valid-a.valid || a.index-b.index);
const matrixView={metric:'overlap',selected:cells[modelIDs.indexOf(INK)][modelIDs.indexOf(QWEN)].index};
const formats={overlap:'Any overlap',severe:'High concentration',coverage:'Coverage'};
const pairTitle = p=>[p.i,p.j].map(i=>modelIDs[i]).join(' × ');
const phase = ()=>matrixData.final?'Window closed':Date.now()/1000>=STUDY.start+STUDY.interval*STUDY.slots?'Partial archive':'Interim results';
const windowLabel = ()=>`${phase()} · ${series.length} / ${STUDY.slots} slots`;
const matrixColor = (v,coverage=false)=>v==null?'#384654':`rgb(${[0,1,2].map(j=>Math.round([23,137,136][j]+(coverage?100-v:v)/100*[232,35,-34][j])).join(',')})`;
const ciRuns = [
 {commit:'8ff8dc79e28f27c6949e194db9976a2a3581b45b',run:'52950118235',time:'2026-12-31T10:43:14Z',backup:QWEN,pct:100,code:1},
 {commit:'b993b6af5e5bca7e813e1176288a4b62e477e17a',run:'52950296205',time:'2026-12-31T10:44:30Z',backup:GLM,pct:0,code:0}
];
function reportPreview(){
 const s=totals(series);
 return `<section class="stats v7Preview" aria-label="Latest evidence">
 <a href="#evidence" class="card"><div class="row">${icon('fork')}<h3>PR #8 · GitHub Actions</h3>${icon('arrow')}</div>
 <div class="checkPath"><b class="orange">Blocked</b>${icon('arrow')}<b class="mint">Passed</b></div><p>Two cloud runs · one historical snapshot</p></a>
 <a href="#report" class="card"><div class="row">${icon('clock')}<h3>72-hour report</h3>${icon('arrow')}</div>
 <div class="checkPath"><b>${s.valid} matched</b> <small>/ ${series.length} slots</small></div><p>${phase()} · ${s.unknown} excluded</p></a>
 <a href="#heatmap" class="card"><div class="row">${icon('grid')}<h3>Risk heatmap</h3>${icon('arrow')}</div>
 <div class="checkPath"><b>190 pairs</b><span class="swatch" aria-hidden="true">${reportPairs.slice(0,24).map(p=>`<i style="background:${matrixColor(p.overlap)}"></i>`).join('')}</span></div><p>20 models · compare overlap and coverage</p></a></section>`;
}
function independentTrial(){
 const repo='https://github.com/Goodluckigweze/subnet-router';
 return `<section class="panel block independent" aria-label="Independent verification by Subnet Router">
 <div class="row"><div class="eyebrow">Independent verification · Subnet Router</div>${ext(repo+'/pull/2','Subnet Router PR #2','btn small')}</div>
 <div class="split">
 <div><h2>First fallback replay</h2>
 <blockquote>“Both predictions matched retry behaviour and X-Model-Fallback header.”</blockquote>
 <b>Goodluck (Subnet Router)</b>
 <p>Goodluck tested the first fallback offline on Subnet Router f26781e with a synthetic catalog, mocked responses and a historical snapshot. Live failover and production adoption are outside this result.</p></div>
 <div><h2>Separate v0.7.0 Action trial</h2>
 <p>Goodluck tested two catalog orders on the same historical snapshot. Both jobs succeeded in advisory mode (<code>warn</code>).</p>
 <div class="trialRow">${ext(repo+'/actions/runs/52988054473','Inkling → Qwen')}<strong class="orange">100% · Blocked</strong></div>
 <div class="trialRow">${ext(repo+'/actions/runs/52988225579','Inkling → GLM')}<strong class="mint">0% · Pass</strong></div>
 <small>Shared miner concentration · Test branch only · No provider key</small></div>
 </div></section>
 <section class="panel block prReview" aria-label="Browser demo review">
 <div class="row"><div class="eyebrow">Browser demo review · PR #1</div>${ext(pr,'View PR #1','btn small')}</div>
 <figure><blockquote>“So yes: that evidence would be enough for me to block the merge under a 0% policy.”</blockquote>
 <figcaption><b>Michael Gasperini (<a class="link" href="https://github.com/TheStreamCode" target="_blank" rel="noopener noreferrer">@TheStreamCode</a>)</b></figcaption></figure>
 <p>Michael reviewed the recorded PR #1 in the browser demo under a 0% shared-miner policy. His extension does not use TaoShield.</p></section>`;
}
function prEvidence(){
 return `<section class="intro"><div class="eyebrow">PR #8 / GitHub Actions</div><div class="row"><h1>A different retry cleared the check</h1>${ext(git+'/pull/8','Open merged PR','btn small')}</div>
 <p>One change moved GLM ahead of Qwen. GitHub ran the same zero-overlap rule on both commits, using the same recorded Chutes snapshot.</p></section>
 <section class="split receipts">${ciRuns.map((r,i)=>`<article class="panel block">
 <div class="row"><span class="eyebrow">0${i+1} / ${i?'Recheck':'Initial run'}</span>${verdict(i?'Passed':'Blocked')}</div>
 <div class="checkPath"><b>Inkling</b>${icon('arrow')}<b class="${i?'mint':'orange'}">${shorten(r.backup)}</b></div>
 <div class="row ciMetric"><div>Shared concentration</div><b class="${i?'mint':'orange'}">${pct(r.pct)}</b></div>
 <div class="bar"><b class="amberFill" style="width:${r.pct}%"></b></div>
 <p>${i?'No shared miner identity was visible. All three jobs passed.':'A single miner identity covered both models. The retry check failed.'}</p>
 <small>${date(r.time)} · Exit ${r.code}</small>
 <div class="row">${ext(git+'/actions/runs/'+r.run,'Run '+r.run)}${ext(git+'/commit/'+r.commit,r.commit.slice(0,7))}</div></article>`).join('')}</section>
 <section class="panel block"><div class="row"><h2>What changed?</h2>${ext(git+'/commit/'+ciRuns[1].commit,'View one-line diff')}</div>
 <div class="diff mono"><div class="orange">− Inkling, Qwen, GLM, Gemma</div><div class="mint">+ Inkling, GLM, Qwen, Gemma</div></div>
 <p>The router retries the first different model after an explicit model error. Both jobs used a synthetic catalog, a $0.00118 budget and the historical snapshot from 28 Dec 2026 at 13:18 UTC. PR #1’s 90% result used another snapshot.</p>
 <small>These runs verify the CI policy. The separate live job checks public metadata. No production failover was tested.</small>
 <div class="actions">${ext(git+'/releases/download/v0.7.0/TaoShield-v0.7.0-PR8-evidence.zip','Get both reports','btn primary')}
 <a href="#router" class="btn">Replay the retry →</a>${ext(git+'/blob/v0.7.0/docs/v07.md','Install the Action')}</div></section>
 ${independentTrial()}`;
}
function studyReport(){
 const s=totals(series), valid=reportPairs.reduce((n,p)=>n+p.valid,0), n=series.length;
 const stats=[[s.valid,'Matched slots'],[s.unknown,'Excluded slots'],[valid.toLocaleString('en-US'),'Valid pair readings'],[pct(rate(n*190-valid,n*190)),'Missing across all pairs']];
 const days=[];
 for(let i=0;i<n;i+=96){
  const rows=series.slice(i,i+96),d=totals(rows);
  days.push(`<tr><th>Day ${i/96+1}${rows.length<96?' *':''}</th><td>${d.valid} / ${rows.length}</td><td>${d.unknown}</td><td>${pct(rate(d.before,d.valid))}</td><td>${pct(rate(d.after,d.valid))}</td></tr>`);
 }
 return `<section class="intro"><div class="eyebrow">SN64 / 72-hour study</div>
 <div class="row"><h1>How often do the models overlap?</h1>${dot(windowLabel())}</div>
 <p>We check 20 Chutes models every 15 minutes. The two fallback choices below are compared only when both have usable evidence.</p>
 <div class="muted">${studyTime(STUDY.start)} – ${studyTime(STUDY.start+STUDY.interval*STUDY.slots)} · Last slot ${studyTime(series.at(-1)[0])}</div></section>
 <section class="panel block reportPanel"><div class="row"><h2>Slots with a shared miner</h2><a class="link" href="#monitor">Inspect the time series →</a></div>
 <div class="split">${[s.before,s.after].map((v,i)=>`<div class="miniCard"><h3>Inkling + ${i?'GLM':'Qwen'}</h3>
 <div class="row"><strong class="${i?'mint':'orange'}">${pct(rate(v,s.valid))}</strong><small>${v} of ${s.valid} matched</small></div>
 <div class="bar"><b class="${i?'greenFill':'amberFill'}" style="width:${rate(v,s.valid)||0}%"></b></div></div>`).join('')}</div>
 <div class="reportStrip" role="img" aria-label="Comparison by scheduled slot">${Array.from({length:STUDY.slots},(_,i)=>{
  const row=series[i], a=row?.[1],b=row?.[2];
  return `<i class="${!row?'future':a==null||b==null?'gapSlot':a>b?'greenFill':a<b?'amberFill':'equalSlot'}" title="Slot ${i+1}"></i>`;
 }).join('')}</div>
 <div class="row stripKey"><small class="mint">GLM lower ${s.lower}</small><small>Equal ${s.equal}</small><small class="orange">GLM higher ${s.higher}</small><small class="lavender">Excluded ${s.unknown}</small><small>Pending ${STUDY.slots-n}</small></div>
 <div class="figures">${stats.map(([v,k])=>`<div><strong>${v}</strong><small>${k}</small></div>`).join('')}</div>
 <h3>Daily overlap rates</h3>
 <table class="daily"><thead><tr><th>Window</th><th>Matched</th><th>Excluded</th><th>Qwen</th><th>GLM</th></tr></thead><tbody>${days.join('')}</tbody></table>
 <small>Each day starts at the first scheduled time. * Partial day. ${matrixData.missed} missed slots. Missing evidence never counts as zero overlap.</small></section>
 <section class="panel block"><div class="row"><h2>Persistent high concentration</h2><a class="link" href="#heatmap">Explore all 190 pairs →</a></div>
 <p>Ranked by the share of valid readings at or above 80% concentration. A pair needs at least 80% coverage to qualify. A gap breaks a consecutive run.</p>
 ${rankingButtons(5)}
 <p>The 20-model catalog is fixed. Public miner identities tell us about concentration. They cannot prove hardware independence or predict outages. Missing observations and repeated readings may bias these results.</p>
 <div class="actions">${button('pairCSV','Download 190 pairs ↓','btn primary')}${button('reportJSON','Report JSON ↓')}${button('printReport','Print / PDF')}${ext(git+'/blob/v0.7.0/docs/v07.md','Study method')}</div></section>`;
}
function rankingButtons(count){
 return `<div class="v7ranking">${ranked.slice(0,count).map((p,i)=>button('rankPick',
  `<small>${String(i+1).padStart(2,'0')}</small><span>${pairName(modelIDs[p.i],modelIDs[p.j])}</span><b class="orange">${pct(p.severe)}</b>${icon('arrow')}`,
  'rankRow',`data-index="${p.index}"`)).join('')||'<small>No qualifying observations yet.</small>'}</div>`;
}
function pairDetails(){
 const p=reportPairs[matrixView.selected];
 return `<div class="eyebrow">Pair ${String(p.i+1).padStart(2,'0')} / ${String(p.j+1).padStart(2,'0')}</div>
 <h2>${pairName(modelIDs[p.i],modelIDs[p.j])}</h2>
 <small>${esc(pairTitle(p))}</small>
 <div class="matrixNumbers">${[[pct(p.overlap),'Any overlap',p.shared,p.valid],[pct(p.severe),'At least 80%',p.high,p.valid],[pct(p.coverage),'Coverage',p.valid,series.length],[p.valid?p.run:'—','Longest high run',null,null]].map(([v,t,a,b])=>`<div><small>${t}</small><b>${v}</b><small>${a===null?'consecutive slots':a+' / '+b+' slots'}</small></div>`).join('')}</div>
 <p>${!p.valid?'No simultaneous observations. Risk is unknown.':p.coverage<80?'Limited coverage. This pair is excluded from the ranking.':'Rates use all valid slots for this pair. The report compares the two fallbacks on matched slots only.'}</p>`;
}
function heatmap(){
 const metric=matrixView.metric;
 const cell=(p,x,y)=>{
  if(!p)return '<i></i>';
  const label=esc(pairTitle(p)+' · '+formats[metric]+' '+pct(p[metric]));
  return `<button data-do="cellPick" data-index="${p.index}" aria-label="${label}" title="${label}" aria-pressed="${p.index===matrixView.selected}" style="background:${matrixColor(p[metric],metric==='coverage')}" tabindex="${x>y&&matrixView.selected===p.index?0:-1}"></button>`;
 };
 const num=i=>String(i+1).padStart(2,'0');
 return `<section class="intro"><div class="eyebrow">SN64 / 20 models / 190 unique pairs</div><div class="row"><h1>Shared miner heatmap</h1>${dot(windowLabel())}</div>
 <p>Select a cell or choose two models. The matrix mirrors each pair across the diagonal. Gray means no valid readings.</p></section>
 <div class="mapLayout"><section class="panel block mapCard"><div class="row"><h2>${formats[metric]}</h2>
 <select id="matrixMetric" aria-label="Heatmap measure">${Object.entries(formats).map(([k,v])=>`<option value="${k}" ${metric===k?'selected':''}>${v}</option>`).join('')}</select></div>
 <p>${{overlap:'Share of valid slots with at least one shared identity.',severe:'Share of valid slots with 80% or greater concentration.',coverage:'Share of elapsed slots with verified data for this pair.'}[metric]}</p>
 <div class="heatGrid"><i></i>${modelIDs.map((_,i)=>`<small>${num(i)}</small>`).join('')}${cells.map((row,y)=>`<small>${num(y)}</small>`+modelIDs.map((_,x)=>cell(row[x],x,y)).join('')).join('')}</div>
 <div class="row heatKey"><small>0%</small><i style="transform:scaleX(${metric==='coverage'?-1:1})"></i><small>100%</small><small>◼ Unknown</small></div>
 <div id="matrixReadout" class="muted"></div></section>
 <div><section class="panel block detailPanel"><div class="pickers">${['i','j'].map((k,n)=>`<label>Model ${n?'B':'A'}<select data-model="${k}"></select></label>`).join('')}</div>
 <div aria-live="polite" id="pairDetails">${pairDetails()}</div></section>
 <section class="panel block topPairs"><div class="row"><h3>Most often ≥80%</h3><a href="#report" class="link">Report →</a></div>${rankingButtons(3)}</section></div></div>
 <div class="actions">${button('pairCSV','Download pair data ↓')}<a href="#report" class="btn primary">Read the report →</a></div>`;
}
function syncPickers(){
 const p=reportPairs[matrixView.selected];
 $('#matrixReadout').textContent=[shorten(modelIDs[p.i]),shorten(modelIDs[p.j])].join(' × ')+' · '+pct(p[matrixView.metric]);
 for(const el of main.querySelectorAll('select[data-model]')){
  const k=matrixView.reverse?(el.dataset.model==='i'?'j':'i'):el.dataset.model;
  el.innerHTML=modelIDs.map((name,i)=>`<option value="${i}" ${i===p[k]?'selected':''} ${i===p[k==='i'?'j':'i']?'disabled':''}>${String(i+1).padStart(2,'0')} · ${esc(shorten(name))}</option>`).join('');
 }
}
function selectCell(index,reverse=false){
 matrixView.reverse=reverse;
 matrixView.selected=index;
 for(const b of main.querySelectorAll('.heatGrid button')){
  const active=Number(b.dataset.index)===index;
  b.setAttribute('aria-pressed',String(active));
  b.tabIndex=active && b===main.querySelector('.heatGrid [data-index="'+index+'"]')?0:-1;
 }
 syncPickers();
 $('#pairDetails').innerHTML=pairDetails();
}
main.addEventListener('change',e=>{
 const el=e.target;
 if(el.id==='matrixMetric'){
  matrixView.metric=el.value;
  main.innerHTML=heatmap();syncPickers();el.blur();$('#matrixMetric').focus({preventScroll:true});
 }else if(el.dataset.model){
  const [a,b]=Array.from(main.querySelectorAll('select[data-model]'),s=>Number(s.value));
  selectCell(cells[a][b].index,a>b);
 }
});
main.addEventListener('keydown',e=>{
 if(!e.target.matches('.heatGrid button'))return;
 const d={ArrowRight:1,ArrowLeft:-1,ArrowDown:21,ArrowUp:-21}[e.key];
 if(!d)return;
 e.preventDefault();
 const grid=[...$('.heatGrid').children];
 let i=grid.indexOf(e.target)+d;
 if(grid[i]?.tagName==='I')i+=d;
 if(grid[i]?.tagName==='BUTTON'){grid[i].focus();selectCell(Number(grid[i].dataset.index))}
});
function publicReport(){
 return {source:'TaoShield · Chutes SN64',window:phase(),start:studyTime(STUDY.start),plannedEnd:studyTime(STUDY.start+STUDY.slots*STUDY.interval),latest:studyTime(series.at(-1)[0]),slots:series.length,missed:matrixData.missed,matched:totals(series),days:[0,96,192].filter(i=>i<series.length).map(i=>totals(series.slice(i,i+96))),pairs:reportPairs.map(p=>({left:modelIDs[p.i],right:modelIDs[p.j],valid:p.valid,shared:p.shared,high:p.high,longest_high_slots:p.run,coverage_pct:p.coverage,overlap_pct:p.overlap,high_pct:p.severe}))};
}
Object.assign(actions,{
 cellPick:b=>selectCell(Number(b.dataset.index)),
 rankPick:b=>{matrixView.reverse=false;matrixView.selected=Number(b.dataset.index);if(location.hash==='#heatmap'){selectCell(matrixView.selected);$('#pairDetails').scrollIntoView({block:'nearest'})}else go('heatmap')},
 reportJSON:()=>exportFile(publicReport(),'taoshield-report.json'),
 printReport:()=>window.print(),
 pairCSV:()=>{
  const pairs=publicReport().pairs;
  const csv=[Object.keys(pairs[0]).join(','),...pairs.map(p=>Object.values(p).join(','))].join('\r\n');
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
  link.download='taoshield-190-pairs.csv';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),15000);
 }
});
