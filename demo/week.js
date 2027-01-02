'use strict';
const data=window.WEEK_DATA, m=data.meta;
const byId=id=>document.getElementById(id);
const text=(id,value)=>{byId(id).textContent=value};
function add(parent,tag,value=''){
 const node=document.createElement(tag);
 node.textContent=value;
 parent.appendChild(node);
 return node;
}
const time=s=>new Date(s).toISOString().slice(0,16).replace('T',' ')+' UTC';
const pct=x=>x==null?'—':Number(x.toFixed(2))+'%';
const short=name=>name.replace(/^(thinkingmachines|google|Qwen|dealignai)\//,'').replace(/-TEE$/,'').replace(/-uncensored$/i,'');
function count(n,label){return n+' '+label+(n===1?'':'s')}
function compare(){
 const primary=byId('model').value;
 const rows=data.rows.filter(x=>x.primary===primary&&x.day===+byId('period').value&&
  x.versions===byId('version').value&&x.shock===byId('shock').value);
 const r=rows[0];
 text('match',count(r.matched,'matched slot')+' · '+r.excluded+' excluded · Primary empty in '+count(r.primary_empty,'slot'));
 byId('rows').replaceChildren();
 for(const x of rows){
  const tr=add(byId('rows'),'tr');
  if(x.strategy==='Fallback Advisor')tr.className='chosen';
  const name=add(add(tr,'td',x.strategy),'small',x.backup==='uniform'?x.choices+' eligible backups':short(x.backup));
  name.title=x.backup;
  add(tr,'td',pct(x.shared_pct));
  const cell=add(tr,'td',pct(x.backup_loss_pct));
  if(x.backup_loss_pct!=null){
   const meter=add(cell,'div');meter.className='meter';
   add(meter,'i').style.width=x.backup_loss_pct+'%';
  }
  add(tr,'td',x.matched?x.empty_slots+' / '+x.matched+' · '+pct(x.empty_pct):'—');
  add(tr,'td',pct(x.backup_survives_given_primary_empty_pct));
 }
 const advisor=rows.find(x=>x.strategy==='Fallback Advisor'),cheap=rows.find(x=>x.strategy==='Latest zero then cheapest');
 let note='No comparable observations. Missing evidence is excluded.';
 if(r.matched){
  const a=advisor.backup_loss_pct,b=cheap.backup_loss_pct;
  note=a===b?'Advisor and the cheapest zero-overlap choice tied on mean backup loss at '+pct(a)+'.':
   'Mean backup loss was '+pct(a)+' for Advisor and '+pct(b)+' for the cheapest zero-overlap choice.';
  if(!m.final)note+=' This early snapshot cannot establish a winner.';
 }
 text('insight',note);
 shortlist();
}
function withinPrice(usd,cap){
 // Compare decimal prices in billionths of a dollar per call.
 return Math.round(Number(usd)*1e9)<=Math.floor(Number(cap)*1e6+1e-7);
}
function shortlist(){
 const primary=byId('model').value;
 text('costTitle',short(primary)+'  /  AT SELECTION');
 const list=data.options[primary].slice().sort((a,b)=>a.cost-b.cost||a.p95-b.p95);
 const valid=['risk','speed','price'].every(k=>byId(k).value!==''&&byId(k).checkValidity());
 const pick=valid&&list.find(x=>100*x.shared<=+byId('risk').value*x.valid&&x.p95<=+byId('speed').value&&withinPrice(x.cost,byId('price').value));
 text('choice',pick?'Lowest estimated price within these limits · '+short(pick.name)+' · $'+(1000*pick.cost).toFixed(3)+' per 1,000 calls':
  valid?'No qualifying backup at selection. Try a higher price or latency limit.':'Enter valid limits within the original selection policy.');
 byId('options').replaceChildren();
 for(const x of list){
  const tr=add(byId('options'),'tr');
  if(x===pick)tr.className='chosen';
  add(tr,'td',short(x.name)).title=x.name;
  for(const v of [x.shared+' / '+x.valid,x.passed+' / '+x.n,x.p95+' ms','$'+(1000*x.cost).toFixed(3)])add(tr,'td',v);
 }
}
function outcome(ms,correct,limit,cap){
 if(cap<1288)return 'skipped';
 if(!correct)return 'error';
 return ms<=limit?'ok':'late';
}
function drill(){
 const total={ok:0,late:0,error:0,skipped:0};
 byId('tiles').replaceChildren();
 data.trace.forEach(([ms,correct],i)=>{
  const state=outcome(ms,correct,+byId('sla').value,+byId('budget').value);
  total[state]++;
  const bar=add(byId('tiles'),'span');
  bar.className=state;
  bar.title='Ticket '+(i+1)+' · '+state+(state==='skipped'?'':' · '+Math.round(ms)+' ms');
 });
 text('score',total.ok+' / '+data.trace.length+' recovered within the deadline');
 text('legend',total.skipped?'Budget prevented all retries. The primary reserve still counts.':
  total.ok+' on time · '+total.late+' late · '+total.error+' failed');
}
function init(){
 text('progress',(m.final?'Closed window':'Interim snapshot')+' · '+m.recorded+' / '+m.planned+' slots recorded');
 text('stamp','Data as of '+time(m.as_of)+' · Static export');
 text('window','Planned window · '+time(m.start)+' to '+time(m.end)+' · Every 15 minutes');
 for(let i=0;i<7;i++){
  const segment=add(byId('rail'),'div');
  add(segment,'i').style.width=Math.min(100,Math.max(0,(m.elapsed-i*96)*100/96))+'%';
  if(i*96<m.elapsed)byId('period').add(new Option('Day '+(i+1),i+1));
 }
 for(const name of Object.keys(data.options))byId('model').add(new Option(short(name),name));
 text('method','Baseline ended '+time(m.baseline)+'. Choices froze at '+time(m.frozen_at)+'. Each primary requires complete observations for every eligible backup within 120 seconds of the primary. Unchanged only requires every deployment ID and version to match selection. All three Advisor groups picked GLM. Quality evidence starts expiring at '+time(m.expired_after)+'.');
 text('checks',m.missed+' missed · '+m.invalid+' invalid · '+m.errors+' capture errors · '+m.changes.changed+' version or deployment changes · '+m.changes.missing+' missing bindings · '+m.changes.repriced+' price changes. Changes count model observations relative to selection.');
 text('digest','Plan SHA-256 · '+m.plan);
 for(const id of ['model','shock','version','period'])byId(id).addEventListener('change',compare);
 for(const id of ['risk','speed','price'])byId(id).addEventListener('input',shortlist);
 for(const id of ['sla','budget'])byId(id).addEventListener('change',drill);
 compare();drill();
}
init();
