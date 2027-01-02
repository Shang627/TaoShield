'use strict';
const $=q=>document.querySelector(q), main=$('#main'), D=RECORDS;
const esc=s=>String(s).replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]));
const date=s=>new Date(s).toISOString().slice(0,16).replace('T',' ')+' UTC';
const pct=v=>v==null?'Unknown':Number(v.toFixed(2))+'%';
const price=v=>v==null?'—':'$'+v;
const git='https://github.com/Shang627/TaoShield';
const pr=git+'/pull/1';
const source=git+'/tree/f406bd8bb3f11634c8dfa424cf53a92f4010fb4d';
const run='https://github.com/Shang627/TaoShield-Ticket-Demo/actions/runs/52500381402';
const ext=(href,t,cls='link')=>`<a href="${href}" rel="noopener noreferrer" target="_blank" class="${cls}">${t} ↗</a>`;
const button=(act,txt,cls='btn',extra='')=>`<button type="button" class="${cls}" data-do="${act}" ${extra}>${txt}</button>`;
const dot=(t,style='')=>`<span class="badge ${style}"><i></i>${t}</span>`;
const verdict=v=>dot(v,v==='Passed'?'good':v==='Blocked'?'warn':'');
const path={play:'M7 4l12 8-12 8z',arrow:'M4 12h16m-6-6 6 6-6 6',grid:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',layers:'m2 7 10-5 10 5-10 5L2 7zm0 5 10 5 10-5M2 17l10 5 10-5',pulse:'M2 12h5l3-9 4 18 3-9h5',check:'m4 13 5 5L20 6',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-9-5v5l4 2',lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3',fork:'M6 3v12a4 4 0 1 0 4 4M6 13h6a6 6 0 0 0 6-6M6 3a3 3 0 1 1-.1 0M18 2a3 3 0 1 1-.1 0'};
const icon=n=>`<svg viewBox="0 0 24 24" width="18" height="18" fill="${n==='play'?'currentColor':'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path[n]}"/></svg>`;
const ui={fixed:false,frame:'watch',ids:[INK,QWEN],route:'throughput',limit:0,only:false,miner:null,removed:false,accuracy:90,latency:6000,cost:0.0006,selected:INK,case:0};
function setPool(frame,ids,strategy='throughput'){
 Object.assign(ui,{frame,ids,route:strategy,only:false,miner:null,removed:false,limit:0});
}
const frame=()=>D[ui.frame];
const pairName=(x,y)=>`${esc(shorten(x))} <span class="cross">×</span> ${esc(shorten(y))}`;
const title=(k,h,p)=>`<div class="intro"><div class="eyebrow">${k}</div><h1>${h}</h1><p>${p}</p></div>`;
function modal(t,x){
 const d=$('#info'); d.innerHTML=`<div class="row"><h2 id="modalTitle">${t}</h2>${button('close','Close ×','btn small')}</div>${x}`;
 d.showModal();
}
function method(){
 modal('Reading the evidence',`<p>All calculations run in your browser. Model strings stay here. No prompts or API keys are needed.</p>
 <h3>Shared concentration</h3><p>For each miner hotkey, take the smaller of its two shares of active, verified instances. Use the largest of those values. 5/5 and 9/10 gives 90%. Miner labels are pseudonyms. They do not identify hardware, traffic share or uptime.</p>
 <h3>Different recordings</h3><p>PR #1 used public data from ${date(D.pr.utc)}. The 20-model snapshot comes from the opening round of a separate 72-hour study on ${date(D.watch.utc)}. It does not refresh automatically. The historical chart uses 25 hourly snapshots from Dec 26–27 UTC.</p>
 <h3>Real responses, synthetic tickets</h3><p>Four models handled the original 120 requests. The separate v0.8 refresh tested nine backups on the same 30 tickets each. A ticket must match all three expected JSON fields within 10 seconds. P95 is the 29th fastest of 30 attempts. Advisor uses token counts and catalog rates. Live CI separately checks deployment, version and age against its packaged evidence.</p>
 <p><a href="./advisor.html#strategies" class="link">Review all four selection rules →</a></p>
 <div class="row">${ext(pr,'PR #1')} ${ext(source.replace('/tree/','/blob/')+'/QUALITY.md','Test method')} ${ext(run,'Quality run')}</div>`);
}
function draw(){
 const routes={overview:home,failure:failureLab,evidence:prEvidence,report:studyReport,heatmap:heatmap,monitor:riskMonitor,router:routerDemo,analyzer:analyzer,simulator:simulator,benchmarks:benchmarks};
 const slug=location.hash.slice(1);
 const route=Object.hasOwn(routes,slug)?slug:'overview';
 document.querySelectorAll('nav a').forEach(a=>a.hash==='#'+route?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'));
 document.title='TaoShield · '+$('nav [aria-current]').textContent;
 main.innerHTML=routes[route]();
 if(route==='heatmap')syncPickers();
 main.focus({preventScroll:true});window.scrollTo(0,0);
}
function go(hash){if(location.hash==='#'+hash)draw();else location.hash=hash}
let notification;
function notify(t){
 clearTimeout(notification);$('#notice').textContent=t; notification=setTimeout(()=>$('#notice').textContent='',2800);
}
function exportFile(obj,name){
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));
 a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),15000);
}
const actions={
 method,close:()=>$('#info').close(),
 showOriginal:()=>toggleTopology(false),showRepair:()=>toggleTopology(true),
 demo:()=>{setPool('pr',[INK,QWEN]);go('analyzer')},
 simulate:()=>{ui.removed=true;ui.miner=null;go('simulator')},
 editPool:()=>go('analyzer'),
 copy:async()=>{try{await navigator.clipboard.writeText(pack(ui.ids,ui.route));notify('Model string copied')}catch{modal('Copy model',`<textarea readonly>${esc(pack(ui.ids,ui.route))}</textarea>`);$('#info textarea').select()}},
};
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-do]'); if(b&&!b.disabled)actions[b.dataset.do]?.(b);
});
window.addEventListener('hashchange',draw);
window.addEventListener('DOMContentLoaded',draw);
