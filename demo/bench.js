'use strict';
function metrics(){
 return [INK,GLM,GEMMA,QWEN].map(n=>{
 const m=D.metrics[n],fail=assess(m,ui),match=frameMatch(n);
 return `<tr><th>${shorten(n)}<small>${date(m.ended)}</small></th>
 <td>${m.passed}/30<small>${(100*m.passed/30).toFixed(1)}%</small></td><td>${m.p95_ms.toLocaleString('en-US')} ms</td>
 <td>$${(+m.metered_usd/30).toFixed(7)}<small>$${m.metered_usd} total</small></td>
 <td>${verdict(fail.length?'Blocked':'Passed')}<small>${fail.join(' · ')||'All thresholds met'}</small></td>
 <td>${match?'Matches':'Changed'}<small>${esc(m.version.slice(0,8))}</small></td></tr>`;
 }).join('');
}
function frameMatch(n){
 const model=D.watch.models[n],m=D.metrics[n];
 return model.version===m.version&&model.deployment===m.chute_id;
}
function detail(){
 const c=D.cases[ui.case],r=c.results[ui.selected];
 return `<div class="row"><b>${esc(c.id)} · ${esc(c.ticket)}</b>${dot(esc(r.result)+' · '+r.ms+' ms',r.result==='pass'?'good':'warn')}</div>
 <div class="split"><div><small>Expected</small><pre>${esc(JSON.stringify(c.expected,null,2))}</pre></div><div><small>${shorten(ui.selected)} response</small><pre>${esc(r.answer||'No response')}</pre></div></div>`;
}
function benchmarks(){
 const point=D.pr, thresholds=ui;
 return title('03　/　Benchmarks','Measure the trade-offs','120 real Chutes requests across four models. Each model received the same 30 synthetic support tickets. No new requests are sent here.')+
 `<section class="panel block">
 <div class="row"><h2>Ticket quality gate</h2>${ext(run,'Recorded CI pass')}</div>
 <p>Move a threshold to rescore the recorded batches. Historical quality and the deployment match are shown separately.</p>
 <div class="split third">${[['accuracy','Minimum on-time accuracy',0,100,1,'%'],['latency','Maximum P95',1000,10000,100,' ms'],['cost','Maximum mean cost',0,0.001,0.00005,'']].map(([k,label,min,max,step,u])=>`<label class="miniCard">${label}<b id="${k}Value">${k==='cost'?'$'+ui[k].toFixed(5):ui[k]+u}</b><input data-metric="${k}" id="${k}" type="range" min="${min}" max="${max}" step="${step}" value="${thresholds[k]}"></label>`).join('')}</div>
 <div class="row"><small>Correct JSON within 10 seconds · USD per ticket</small>${button('reset','Reset thresholds','link')}</div>
 <div class="scroll"><table><thead><tr><th>Model / test end</th><th>On time</th><th>P95</th><th>Mean cost</th><th>Batch score</th><th>Version¹</th></tr></thead><tbody id="scores">${metrics()}</tbody></table></div>
 <small>¹ Compared with the snapshot at ${date(D.watch.utc)}. CI requires matching versions and evidence no older than 168 hours. Scores here are historical, not release approval.</small>
 <div class="note">${icon('clock')}<div>The original two-member quality check used Inkling and GLM. The earlier batch reaches its 168-hour limit on ${date(Date.parse(D.metrics[GLM].ended)+168*3600000)}. Live checks require refreshed measurements after expiry.</div></div></section>
 <section class="panel block"><h2>Choosing Inkling’s partner</h2><p>Compare the submitted model, the cheapest of the three alternatives and the repair at the same PR snapshot. The ceiling is $0.00118 for 1,000 input and 200 output tokens.</p>
 <div class="split third">${[QWEN,GEMMA,GLM].map((n,i)=>`<div class="miniCard"><small>${['Original selection','Lowest list cost','TaoShield repair'][i]}</small><h3>${shorten(n)}</h3>
 <strong class="${i===2?'mint':'orange'}">${pct(pair(point,INK,n).pct)}</strong><p>shared concentration</p>
 <small>List estimate · ${price(point.models[n].usd)}</small></div>`).join('')}</div>
 <p>GLM removed visible overlap but increased the partner estimate by 96% over Qwen. These prices describe model choices, not a measured routing bill.</p></section>
 <section class="panel block"><div class="row"><h2>Inspect a response</h2>${button('nextFailure','Next missed ticket →','link')}</div>
 <div class="split"><label>Model<select id="caseModel">${D.names.map(n=>`<option value="${n}" ${ui.selected===n?'selected':''}>${shorten(n)}</option>`).join('')}</select></label>
 <label>Ticket<select id="caseId">${D.cases.map((c,i)=>`<option value="${i}" ${ui.case===i?'selected':''}>${c.id}</option>`).join('')}</select></label></div>
 <div id="response" aria-live="polite">${detail()}</div>${button('exportCases','Download recorded results ↓','btn')}</section>`;
}
const showCase=()=>$('#response').innerHTML=detail();
main.addEventListener('input',e=>{
 const key=e.target.dataset.metric;if(!key)return;
 ui[key]=Number(e.target.value);
 $('#'+key+'Value').textContent=key==='cost'?'$'+ui[key].toFixed(5):ui[key]+(key==='accuracy'?'%':' ms');
 $('#scores').innerHTML=metrics();
});
main.addEventListener('change',e=>{
 if(e.target.id==='caseModel'){ui.selected=e.target.value;showCase()}
 if(e.target.id==='caseId'){ui.case=+e.target.value;showCase()}
});
Object.assign(actions,{
 reset:()=>{Object.assign(ui,{accuracy:90,latency:6000,cost:.0006});main.innerHTML=benchmarks()},
 nextFailure:()=>{if(D.cases.every(c=>c.results[ui.selected].result==='pass')){notify('All 30 tickets passed for this model.');return}for(let j=1;j<=30;j++){const i=(ui.case+j)%30;if(D.cases[i].results[ui.selected].result!=='pass'){ui.case=i;break}}$('#caseId').value=ui.case;showCase()},
 exportCases:()=>exportFile({models:D.metrics,cases:D.cases},'taoshield-120.json')
});
