'use strict';
// Fixed trial windows. Slot indexes refer to the 72-hour plan, never to a compressed time axis.
const lab={shock:1, phase:'ready', slot:-1, window:'replay'};
function impact(row, index, shock){
 const left=j=>row[j][0]-row[j][shock];
 return left(0)>0?'primary':left(index)>0?'backup':'empty';
}
function stressSummary(pool,shock,stableOnly=false){
 const rows=pool.rows.filter((r,i)=>r&&(!stableOnly||pool.stable[i]));
 const n=rows.length, primaryEmpty=rows.filter(r=>r[0][0]===r[0][shock]).length;
 const results=Object.entries(pool.choices).map(([strategy,ids])=>{
  let empty=0,loss=0;
  for(const row of rows)for(const j of ids){
   empty+=Number(impact(row,j,shock)==='empty');
   loss+=row[j][shock]/row[j][0];
  }
  const avg=v=>n?v/(ids.length*n)*100:null;
  return {strategy,models:ids.map(i=>pool.models[i]),emptySlots:empty/ids.length,
    emptyPct:avg(empty),backupLossPct:avg(loss),
    rescuePct:primaryEmpty?100*(1-empty/(primaryEmpty*ids.length)):null};
 });
 return {matched:n,excluded:pool.rows.length-n,primaryEmpty,results};
}
const labTime=i=>date(1000*(FAILURE.start+i*FAILURE.step));
const labRoutes=()=>FAILURE.routes.rows;
const labPool=()=>lab.window==='stable'?FAILURE.replay:FAILURE[lab.window];
const labStatus=['Observed counts','Simulated failure','Restored counts'];
const labWindows={replay:'Historical replay',stable:'Same versions',forward:'After selection'};
const labHint={
 replay:'First-day rankings with later quality tests. We exclude any slot missing at least one of the nine comparisons.',
 stable:'Only historical slots matching all ten model deployments and versions at the ticket refresh.',
 forward:'Choices fixed on Jan 1 at 12:22 UTC, before these readings. Only 11 matched checks. Interpret cautiously.'
};
function labSelect(first,kind){
 const rows=labRoutes();
 for(let i=0;i<rows.length;i++){
  const index=(first+i)%rows.length,r=rows[index];
  if(kind==='gap'?!r:r&&impact(r,1,lab.shock)===kind)return index;
 }
 return -1;
}
function labExperiment(){
 const pool=labPool();
 return {shock:lab.shock===1?'largest':'all-primary',window:lab.window,
  routes:stressSummary(FAILURE.routes,lab.shock),
  strategies:stressSummary(pool,lab.shock,lab.window==='stable')};
}
function labInstances(item){
 const [total]=item, lost=lab.phase==='down'?item[lab.shock]:0;
 return `<div class="fl-count"><b>${total-lost}<small> / ${total}</small></b><div class="fl-dots" aria-hidden="true">${Array.from({length:total},(_,i)=>`<i class="${i>=total-lost?'fl-out':''}"></i>`).join('')}</div></div>`;
}
function labFrame(){
 const i=lab.slot, r=labRoutes()[i], down=lab.phase==='down';
 const status=labStatus[['ready','down','restored'].indexOf(lab.phase)];
 const state=r?dot(status,down?'warn':'good'):dot('Excluded');
 const head=`<div class="fl-line"><span class="mono">#${String(i+1).padStart(3,'0')} · ${labTime(i)}</span>${state}</div>`;
 if(!r)return head+'<div class="fl-gap"><h3>Incomplete evidence</h3><p>One or both pairs cannot be verified. This slot contributes to neither route.</p></div>';
 const card=(j,name)=>{
  const result=down?impact(r,j,lab.shock):'primary';
  const tag=result==='empty'?'No survivors':result==='backup'?'Backup remains':'Primary remains';
  return `<div class="fl-route ${result==='empty'?'fl-zero':''}"><div class="fl-line"><span>${name}</span><strong>${tag}</strong></div>
    <div class="fl-node"><b>${esc(shorten(FAILURE.routes.models[j]))}</b>${labInstances(r[j])}</div></div>`;
 };
 return head+`<div class="fl-network"><div class="fl-primary"><span>Primary</span><div class="fl-node"><b>Inkling 2 Mini</b>${labInstances(r[0])}</div></div>
 <div class="fl-branch" aria-hidden="true"><i></i><i></i></div>
 <div class="fl-paths">${card(1,'Original')}${card(2,'Repaired')}</div></div>
 <div class="fl-key"><span><i></i>Remaining instance</span><span><i class="fl-out"></i>Removed</span></div>`;
}
function labPreview(){
 const r=labRoutes()[lab.slot];
 const outcome=r?{primary:'Primary remains',backup:'Backup only',empty:'Both empty'}[impact(r,1,lab.shock)]:'Excluded';
 return labTime(lab.slot)+' · '+outcome;
}
function labTimeline(){
 const rows=labRoutes();
 return `<div class="fl-line"><h3>Original route · fault preview</h3><small>288 slots · 15 min each</small></div>
 <div class="fl-strip" aria-hidden="true">${rows.map((r,i)=>`<i class="${r?impact(r,1,lab.shock):'unknown'} ${i===lab.slot?'picked':''}"></i>`).join('')}</div>
 <input id="labRange" type="range" aria-label="Study slot" aria-valuetext="${labTime(lab.slot)}" min="0" max="${rows.length-1}" value="${lab.slot}">
 <div class="fl-line fl-dates"><span>Dec 29</span><output id="labPreview" for="labRange">${labPreview()}</output><span>Jan 1</span></div>
 <div class="fl-key"><span><i></i>Primary remains</span><span><i class="backup"></i>Backup only</span><span><i class="empty"></i>Both empty</span><span><i class="unknown"></i>Excluded</span></div>
 <div class="fl-jumps">${[['empty','Next full loss'],['backup','Next backup only'],['gap','Next gap']].map(([key,text])=>button('flJump',text,'link',`data-kind="${key}"`)).join('')}</div>`;
}
function labCompare(){
 const {matched,excluded,primaryEmpty,results}=labExperiment().strategies;
 const label=ids=>ids.length>1?'Uniform draw · '+ids.length+' backups':shorten(ids[0]);
 function bar(x,title,tone){
  return `<div class="fl-metric"><div class="fl-line"><span>${title}</span><b>${pct(x)}</b></div><div class="fl-meter"><i style="width:${x||0}%;background:${tone}"></i></div></div>`;
 }
 return `<div class="fl-line"><h2>Four ways to choose a backup</h2>
 <div class="fl-tabs">${Object.entries(labWindows).map(([k,s])=>button('flWindow',s,'chip',`data-window="${k}" aria-pressed="${lab.window===k}"`)).join('')}</div></div>
 <p><b>${matched} matched · ${excluded} excluded · ${primaryEmpty} with no primary left.</b> ${labHint[lab.window]}</p>
 <div class="fl-table">${results.map(r=>`<div class="fl-row"><div title="${esc(r.models.join(', '))}"><h3>${esc(r.strategy)}</h3><small>${esc(label(r.models))}</small></div>
 ${bar(r.emptyPct,'Both empty','var(--orange)')}${bar(r.backupLossPct,'Backup loss','#84baff')}
 <div class="fl-reach"><span>Backup survives*</span><b>${r.rescuePct==null?'N/A':pct(r.rescuePct)}</b></div></div>`).join('')}</div>
 <p class="fl-fine">* Among slots with zero primary instances, how often did at least one backup instance remain? N/A means the primary always retained an instance. The Advisor uses the lowest-risk rule. Backup loss averages the fraction of backup instances removed in each matched slot. Uniform random is the exact average over nine fixed choices.</p>
 <a href="./advisor.html#strategies" class="link">Review the original selection rules →</a>`;
}
function labRollup(){
 const r=labExperiment().routes;
 return `<div class="fl-line"><h2>Both models empty</h2>${dot('72 h · simulated')}</div>
 <p>${r.matched} matched slots · ${r.excluded} excluded</p>
 ${r.results.map((s,i)=>`<div class="fl-score"><div class="fl-line"><b>${i?'GLM · repaired':'Qwen · original'}</b><span>${pct(s.emptyPct)}</span></div><strong>${s.emptySlots} <small>/ ${r.matched}</small></strong><div class="fl-meter"><i style="width:${s.emptyPct||0}%;background:${i?'var(--mint)':'var(--orange)'}"></i></div></div>`).join('')}
 <p>Inkling alone loses every visible instance in <b>${r.primaryEmpty}</b> slots. Both routes face the same removal in each slot.</p>
 <a href="#report" class="link">See the observed overlap →</a>`;
}
function failureLab(){
 if(lab.slot<0)lab.slot=labSelect(0,'empty');
 return `<section id="faultLab">
 <div class="fl-heading"><div><div class="eyebrow"><i></i>Failure lab / offline simulation</div><h1>What survives a miner failure?</h1></div>
 ${button('flExport','Export results ↓','btn small')}</div>
 <p>Remove visible instances from a recorded Chutes snapshot. A survivor does not guarantee service. No live requests are sent.</p>
 <div class="fl-controls"><div class="fl-tabs">${['Largest miner','All primary miners'].map((s,i)=>button('flShock',s,'chip',`data-shock="${i+1}" aria-pressed="${lab.shock===i+1}"`)).join('')}</div>
 <span>${lab.shock===1?'Remove the miner with the most Inkling instances from every model.':'Remove all miners hosting Inkling from every model.'}</span></div>
 <div class="fl-grid"><div class="panel fl-stage"><div id="labFrame" aria-live="polite">${labFrame()}</div>
 <div class="fl-buttons">${button('flFail',icon('pulse')+'Simulate Miner Failure','btn primary',lab.phase==='down'||!labRoutes()[lab.slot]?'disabled':'')}${button('flRestore','Restore instances','btn',lab.phase!=='down'||!labRoutes()[lab.slot]?'disabled':'')}</div></div>
 <aside class="panel" id="labStats">${labRollup()}</aside></div>
 <section class="panel fl-history">${labTimeline()}</section>
 <section class="panel fl-comparison" id="labCompare">${labCompare()}</section>
 <details class="panel"><summary>Assumptions and limits</summary><p>Each slot starts independently from the recorded active, verified counts. Ties for largest use the first identity in lexical order. Times indicate scheduled slots in UTC. The demo opens on the first simulated full loss for the original pair. The timeline and tables always show the selected stress scenario. Restore returns the inspected slot to its recorded counts immediately.</p>
 <p>Neither spare capacity, routing success, traffic nor recovery time was measured. A miner identity can span hardware, and different identities can share infrastructure. The four rules use a fixed set of choices, including the risk-first Advisor. They require evidence for all nine backups, so their denominator differs from the two-route comparison. Missing observations never count as survivors.</p><a href="#simulator" class="link">Explore individual miners in the snapshot simulator →</a></details></section>`;
}
function labUpdate(){
 const r=labRoutes()[lab.slot];
 $('#labFrame').innerHTML=labFrame();
 $('#faultLab [data-do="flFail"]').disabled=!r||lab.phase==='down';
 $('#faultLab [data-do="flRestore"]').disabled=!r||lab.phase!=='down';
 const range=$('#labRange');
 $('#labPreview').textContent=labPreview();
 range.value=lab.slot;range.setAttribute('aria-valuetext',labTime(lab.slot));
 $('.fl-strip .picked')?.classList.remove('picked');
 $('.fl-strip').children[lab.slot].classList.add('picked');
}
document.addEventListener('input',e=>{
 if(e.target.id==='labRange'){lab.slot=Number(e.target.value);labUpdate()}
});
Object.assign(actions,{
 flFail(){lab.phase='down';labUpdate()},
 flRestore(){lab.phase='restored';labUpdate()},
 flJump(b){const slot=labSelect(lab.slot+1,b.dataset.kind);if(slot<0)return notify('No matching slot');lab.slot=slot;labUpdate();$('#labFrame').scrollIntoView({block:'nearest'})},
 flShock(b){
  lab.shock=Number(b.dataset.shock);
  main.innerHTML=failureLab();
  $('#faultLab [data-shock="'+lab.shock+'"]').focus({preventScroll:true});
 },
 flWindow(b){
  lab.window=b.dataset.window;
  $('#labCompare').innerHTML=labCompare();
  $('#labCompare [data-window="'+lab.window+'"]').focus({preventScroll:true});
 },
 flExport(){
  exportFile({schema:1,simulation:true,assumption:'Remove across all models in each snapshot. Counts do not predict uptime.',
   selectedSlot:lab.slot+1,slotNumbering:"one-based selection, zero-based pool offsets",columns:["observed","removedLargest","removedAllPrimary"],phase:lab.phase,...labExperiment(),evidence:FAILURE},'taoshield-failure-lab.json');
 }
});
