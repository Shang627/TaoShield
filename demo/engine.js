'use strict';
const [INK,QWEN,GLM,GEMMA]=RECORDS.names;
const names={[INK]:'Inkling 2 Mini',[QWEN]:'Qwen 3.5 27B',[GLM]:'GLM 5.3 Flash',[GEMMA]:'Gemma 4 26B'};
const shorten=id=>names[id]||id.split('/').at(-1).replace(/-TEE$/,'');
const sum=obj=>Object.values(obj).reduce((a,b)=>a+b,0);
function parse(value,models){
 const [raw,strategy,...more]=value.trim().split(':');
 if(more.length||strategy!==undefined&&!['latency','throughput'].includes(strategy)) throw Error('Use one optional suffix, :latency or :throughput, at the end.');
 const ids=raw.split(',').map(i=>i.trim());
 if(ids.length<2||ids.length>20||ids.some(i=>!i)) throw Error('Enter 2–20 non-empty IDs, separated by commas.');
 if(new Set(ids).size!==ids.length) throw Error('Each model can appear only once.');
 if(ids.some(id=>!Object.hasOwn(models,id))) throw Error('One or more IDs are outside this snapshot. Pick from the recorded catalog below.');
 return {ids,strategy:strategy||'ordered'};
}
const pack=(ids,r)=>ids.join(',')+(r==='ordered'?'':':'+r);
function pair(frame,x,y,limit=0){
 const a=frame.models[x],b=frame.models[y],out={x,y};
 const error=a.error||b.error||(Math.abs(a.time-b.time)>120?'Sample times differ by over 120 seconds':null);
 if(error)return {...out,status:'Unknown',error,pct:null};
 let pct=0,key=null;
 const l=sum(a.counts),r=sum(b.counts);
 for(const k of Object.keys(a.counts).sort()){
  const share=Math.min(a.counts[k]/l,(b.counts[k]||0)/r)*100;
  if(share>pct){pct=share;key=k}
 }
 return {...out,key,pct,l,r,status:pct===100||pct>limit+1e-10?'Blocked':'Passed'};
}
function audit(frame,ids,limit){
 const checks=ids.flatMap((x,i)=>ids.slice(i+1).map(y=>pair(frame,x,y,limit)));
 const rank={Unknown:2,Blocked:1,Passed:0};
 checks.sort((a,b)=>rank[b.status]-rank[a.status]||b.pct-a.pct);
 return {checks,status:checks[0].status};
}
function survivors(frame,ids,k){
 return ids.map(n=>{const m=frame.models[n];if(m.error)return null;const total=sum(m.counts);return {total,left:total-(m.counts[k]||0)}});
}
function timeline(){
 return RECORDS.history.map(frame=>{
  const x=pair(frame,INK,QWEN), y=pair(frame,INK,GLM);
  const miner=Object.entries(frame.models[INK].counts).sort(([k,a],[l,b])=>b-a||k.localeCompare(l))[0]?.[0];
  const lost=n=>survivors(frame,[INK,n],miner).every(s=>s?.left===0);
  const valid=x.pct!=null&&y.pct!=null;
  return {utc:frame.utc,valid,prior:x.pct,after:y.pct,beforeLoss:valid&&lost(QWEN),afterLoss:valid&&lost(GLM)};
 });
}
function assess(m,p){
 const failed=[];
 if(m.passed*100<m.requests*p.accuracy)failed.push('Accuracy');
 if(m.p95_ms>p.latency)failed.push('P95');
 if(+m.metered_usd>p.cost*m.requests+1e-12)failed.push('Cost');
 return failed;
}
