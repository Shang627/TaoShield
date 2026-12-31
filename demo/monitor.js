'use strict';
const studyTime = seconds => date(seconds * 1000);
const shortTime = t => studyTime(t).slice(5,16);
const series = STUDY.rows;
const watchView = {hours:0, index:series.length-1};
function totals(rows){
 const result={valid:0,lower:0,higher:0,equal:0,unknown:0,before:0,after:0};
 for(const [,a,b] of rows){
  if(a==null || b==null){ result.unknown++; continue }
  result.valid++;
  result[a>b?'lower':b>a?'higher':'equal']++;
  if(a>0)result.before++;
  if(b>0)result.after++;
 }
 return result;
}
function studyPreview(){
 const s=totals(series);
 return `<div class="split highlights">
 <a href="#monitor" class="card"><div class="row">${icon('pulse')}<h3>Continuous risk monitor</h3>${icon('arrow')}</div>
 <p>Lower overlap in <b>${s.lower} of ${s.valid}</b> matched checks · ${s.unknown} unknown</p>
 <div class="ticks">${series.map(([,a,b])=>`<i class="${a==null||b==null?'gapSlot':a>b?'greenFill':a<b?'amberFill':''}"></i>`).join('')}</div></a>
 <a href="#router" class="card"><div class="row">${icon('fork')}<h3>Subnet Router replay</h3>${icon('arrow')}</div>
 <p>Change catalog order and verify the retry header.</p>
 <div class="mini">Inkling ${icon('arrow')} <span class="orange">Qwen · 100%</span> <span class="cross">/</span> <em>GLM · 0%</em></div></a></div>`;
}
function windowStart(){
 return watchView.hours? Math.max(0,series.length-watchView.hours*3600/STUDY.interval):0;
}
function transitions(rows){
 const events=[];
 const state=v=>v==null?'Unknown':v>0?'Shared':'Clear';
 rows.forEach((row,i)=>{
  for(const j of [1,2]){
   const current=state(row[j]);
   const previous=i?state(rows[i-1][j]):'Baseline';
   if(previous!==current)events.push({i,j,current,previous});
  }
 });
 return events.reverse();
}
function chartLane(rows,j){
 return `<div class="lane"><div class="row"><b>${j===1?'Original · Qwen':'Repaired · GLM'}</b><small>0 – 100%</small></div>
 <div class="columns" aria-hidden="true" style="--count:${rows.length}">
 ${rows.map(([t,...values])=>{
  const v=values[j-1];
  return `<i title="${studyTime(t)} · ${pct(v)}" class="${v==null?'gapSlot':v===0?'greenFill':'amberFill'}" style="height:${v==null?100:Math.max(v,4)}%"></i>`;
 }).join('')}</div></div>`;
}
function readSlot(){
 const i=watchView.index,[t,a,b]=series[i];
 const status=a==null||b==null?dot('Excluded · unknown'):a>b?dot('Lower overlap','good'):a===b?dot('Unchanged'):dot('Higher overlap','warn');
 return `<div class="mini">${icon('clock')} #${i+1} · ${studyTime(t)}</div>
 <div>Qwen <b class="${a>0?'orange':a===0?'mint':''}">${pct(a)}</b>　 GLM <b class="${b>0?'orange':b===0?'mint':''}">${pct(b)}</b></div>${status}`;
}
function riskMonitor(){
 const start=windowStart(),rows=series.slice(start),s=totals(rows);
 const end=STUDY.start+STUDY.interval*STUDY.slots;
 const label=STUDY.report.final?'Window closed':Date.now()/1000>=end?'Partial archive':'Partial snapshot';
 const changes=transitions(series).filter(e=>e.i>=start);
 const stat=(label,value,note,tone='')=>`<div><small>${label}</small><strong class="${tone}">${value} <small>/ ${s.valid}</small></strong><small>${note}</small></div>`;
 return `<section class="intro"><div class="eyebrow">Chutes / 72-hour study</div>
 <div class="row"><h1>Continuous risk monitor</h1>${dot(label+' · '+series.length+' / '+STUDY.slots+' slots')}</div>
 <p>Does replacing Qwen with GLM reduce Inkling’s shared miner exposure over time?</p>
 <div class="muted">Last slot ${studyTime(series.at(-1)[0])} · 15-minute cadence · <a class="link" href="#report">Read the 72h report →</a></div></section>
 <section class="panel block study">
 <div class="row"><h2>Shared concentration</h2>
 <div class="switch" aria-label="Time window">${[6,12,24,0].map(h=>button('windowSize',h?h+'h':'All','',`data-hours="${h}" aria-pressed="${watchView.hours===h}"`)).join('')}</div></div>
 <div class="figures">${stat('Original · shared',s.before,'Inkling + Qwen',s.before?'orange':'')}
 ${stat('Repaired · shared',s.after,'Inkling + GLM',s.after?'orange':s.valid?'mint':'')}
 ${stat('Lower overlap',s.lower,`${s.equal} equal · ${s.higher} higher`,'mint')}
 <div><small>Unknown</small><strong>${s.unknown} <small>/ ${rows.length}</small></strong><small>Excluded from comparison</small></div></div>
 <div class="key"><span class="orange">■ Shared</span><em>━ 0% overlap</em><span class="lavender">▧ Unknown</span></div>
 <div class="plots" style="--cursor:${100*(watchView.index-start+.5)/rows.length}%">${chartLane(rows,1)}${chartLane(rows,2)}</div>
 <div class="row"><small>${shortTime(rows[0][0])}</small><small>${shortTime(rows.at(-1)[0])} UTC</small></div>
 <input id="scrub" aria-label="Inspect study slot" type="range" min="${start}" max="${series.length-1}" value="${watchView.index}">
 <div id="reading" class="row miniCard" aria-live="polite">${readSlot()}</div>
 <div class="row controls"><small>Select a bar or drag the slider to inspect a slot.</small>${button('exportStudy','Export window ↓','link')}</div></section>
 <div class="split"><section class="panel block"><div class="row"><h2>Risk changes</h2><small>${changes.length} events</small></div>
 <div class="changeList">${changes.map(e=>`<button data-do="eventSlot" data-slot="${e.i}"><small>${shortTime(series[e.i][0])}</small><b>${e.j===1?'Qwen':'GLM'}</b><span>${e.previous} → <span class="${e.current==='Clear'?'mint':e.current==='Shared'?'orange':'lavender'}">${e.current}</span></span></button>`).join('')||'<p>No status changes during this window.</p>'}</div></section>
 <section class="panel block"><h2>How to read this study</h2>
 <p>Any shared miner counts as exposure. Both pools must have reliable ownership data from the same slot, with model observations at most 120 seconds apart. Gray-purple stripes mark missing or uncertain evidence.</p>
 <p>Zero overlap means no common miner identity was visible. Hardware and outage risk remain unknown.</p>
 <div class="row">${button('method','View methodology','link')}<a class="link" href="#router">Replay Subnet Router →</a></div></section></div>`;
}
function inspectSlot(index){
 watchView.index=Math.max(windowStart(),Math.min(index,series.length-1));
 $('#scrub').value=watchView.index;
 $('.plots').style.setProperty('--cursor',100*(watchView.index-windowStart()+.5)/(series.length-windowStart())+'%');
 $('#reading').innerHTML=readSlot();
}
main.addEventListener('input',e=>{if(e.target.id==='scrub')inspectSlot(Number(e.target.value))});
main.addEventListener('click',e=>{
 const plot=e.target.closest('.columns');
 if(!plot)return;
 const box=plot.getBoundingClientRect();
 inspectSlot(windowStart()+Math.floor((e.clientX-box.left)/box.width*(series.length-windowStart())));
});
Object.assign(actions,{
 windowSize:b=>{
  watchView.hours=Number(b.dataset.hours);
  watchView.index=Math.max(windowStart(),watchView.index);
  main.innerHTML=riskMonitor();
  $('.study [aria-pressed=true]').focus({preventScroll:true});
 },
 eventSlot:b=>{inspectSlot(Number(b.dataset.slot));$('#scrub').focus({preventScroll:true});$('#reading').scrollIntoView({block:'nearest'})},
 exportStudy:()=>exportFile({
  source:'Chutes SN64 · public metadata',intervalSeconds:STUDY.interval,
  columns:['slot UTC','Inkling + Qwen (%)','Inkling + GLM (%)'],
  unknown:null,rows:series.slice(windowStart()).map(([t,a,b])=>[new Date(t*1000).toISOString(),a,b])
 },'taoshield-risk.json')
});
