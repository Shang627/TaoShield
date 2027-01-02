const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');

test('public Advisor includes only aggregate results and separates post-selection evidence',()=>{
  const page=readFileSync(join(__dirname,'..','demo','advisor.html'),'utf8');
  const data=JSON.parse(page.match(/const DATA=(.*), R=DATA\.report,/)[1]);
  const {experiment,forward,quality,options}=data.report;
  assert.deepEqual([experiment.matched,experiment.stable,experiment.excluded],[139,61,41]);
  assert.deepEqual(experiment.results.map(r=>r.shared_pct),[74.02,100,95.68,0]);
  assert.deepEqual([forward.matched,forward.planned],[11,12]);
  assert.equal(quality.reduce((n,t)=>n+t.passed,0),261);
  assert.equal(quality.length,9);
  assert.match(options.balanced.choice,/DeepSeek/);
  assert.equal(options.cost.exportable,false);
  assert.doesNotMatch(JSON.stringify(data),/miner_hotkey|chute_id|instance_id|observations|owners|bearer |cpk_|[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}/i);
});
const bundle = ['records', 'engine'].map(name => readFileSync(join(__dirname, '..', 'demo', name + '.js'), 'utf8')).join('\n');
const {D, INK, GLM, QWEN, parse, pack, pair, audit, survivors, timeline, assess} =
  vm.runInNewContext(bundle + '\n({D:RECORDS,INK,GLM,QWEN,parse,pack,pair,audit,survivors,timeline,assess})');

test('PR evidence, counterfactual and exit counts agree', () => {
  const p = pair(D.pr, INK, QWEN);
  assert.equal(p.pct, 90);
  assert.equal(p.status, 'Blocked');
  assert.equal(pair(D.fixed, INK, GLM).pct, 0);
  assert.equal(pair(D.pr, INK, GLM).status, 'Passed');
  for (const [id,left] of [[QWEN,1],[GLM,2]]) {
    assert.equal(survivors(D.pr,[INK,id],p.key).reduce((n,s)=>n+s.left,0),left);
  }
});

test('all combinations retain unknowns and exclude stale data', () => {
  const ids = Object.keys(D.watch.models);
  const {checks,status} = audit(D.watch,ids,0);
  assert.equal(status,'Unknown');
  assert.equal(checks.length,190);
  assert.equal(checks.filter(p=>p.pct===null).length,99);
  assert.equal(checks.filter(p=>p.pct>0).length,27);
  const m = t=>({counts:{a:1},time:t});
  assert.equal(pair({models:{a:m(0),b:m(121)}},'a','b').pct,null);
  assert.equal(pair({models:{a:m(0),b:m(120)}},'a','b',100).status,'Blocked');
});

test('model IDs and strategies are validated', () => {
  const models=D.watch.models;
  for(const strategy of ['latency','throughput','ordered']) {
    const value=pack([INK,GLM],strategy);
    assert.equal(parse(value,models).strategy,strategy);
  }
  for(const bad of [INK,INK+','+INK,INK+',__proto__',INK+','+GLM+':foo',INK+',,'+GLM])
    assert.throws(()=>parse(bad,models));
});

test('historical comparison uses only matching observations', () => {
  const rows=timeline();
  assert.equal(rows.length,25);
  assert.equal(rows.filter(r=>r.valid).length,21);
  assert.equal(rows.filter(r=>r.beforeLoss).length,12);
  assert.equal(rows.filter(r=>r.afterLoss).length,0);
});

test('ticket totals and adjustable thresholds', () => {
  assert.equal(D.cases.length,30);
  assert.equal(D.names.length,4);
  for(const n of D.names){
    assert.equal(D.cases.filter(c=>c.results[n].result==='pass').length,D.metrics[n].passed);
  }
  assert.equal(Object.values(D.metrics).reduce((s,m)=>s+m.passed,0),114);
  const policy={accuracy:90, latency:6000, cost:0.0006};
  assert.equal(assess(D.metrics[GLM],policy).length,0);
  assert.equal(assess(D.metrics[GLM],{...policy,latency:5000})[0],'P95');
  assert.equal(assess(D.metrics[INK],{...policy,accuracy:100})[0],'Accuracy');
  assert.equal(assess(D.metrics[GLM],{...policy,cost:0.0005})[0],'Cost');
});

const demo = vm.runInNewContext(
  ['records','engine','study','contract','demo','monitor','router','report','overview','pool','bench','failure-data','failure']
    .map(name => readFileSync(join(__dirname,'..','demo',name+'.js'),'utf8')).join('\n')+
    '\n({STUDY,CONTRACT,retryCheck,totals,transitions,home,riskMonitor,routerDemo,routerView,prEvidence,studyReport,heatmap,publicReport,ranked,matrixColor,FAILURE,impact,stressSummary,failureLab,lab})',
  {document:{querySelector:()=>({addEventListener(){}}),addEventListener(){}},window:{addEventListener(){}}}
);
test('the 190-pair aggregate preserves unavailable evidence and cloud run links',()=>{
  const r=demo.publicReport();
  assert.equal(r.pairs.length,190);
  assert.equal(new Set(r.pairs.map(p=>p.left+'|'+p.right)).size,190);
  for(const pair of r.pairs){
    assert.ok(pair.valid<=r.slots-r.missed && pair.shared<=pair.valid && pair.high<=pair.shared);
    assert.equal(pair.overlap_pct,pair.valid?100*pair.shared/pair.valid:null);
  }
  for(const p of demo.ranked) assert.ok(p.coverage>=80 && p.high>0);
  assert.notEqual(demo.matrixColor(null),demo.matrixColor(0));
  assert.notEqual(demo.matrixColor(0),demo.matrixColor(100));
  assert.equal((demo.heatmap().match(/data-do="cellPick"/g)||[]).length,380);
  assert.match(demo.studyReport(),/Daily overlap/);
  assert.match(demo.prEvidence(),/52950118235/);
  assert.match(demo.prEvidence(),/52950296205/);
});
test('campaign comparisons preserve gaps, ties and regressions',()=>{
  const rows=[[1,100,0],[2,0,0],[3,null,0],[4,0,null],[5,0,20]];
  assert.deepEqual({...demo.totals(rows)},{valid:3,lower:1,higher:1,equal:1,unknown:2,before:1,after:1});
  assert.equal(demo.transitions(rows).filter(e=>e.current==='Unknown').length,2);
  const {STUDY:s}=demo;
  assert.equal(s.slots,288);
  assert.ok(s.rows.length>0 && s.rows.length<=s.slots);
  s.rows.forEach(([t,a,b],i)=>{
    assert.equal(Math.floor((t-s.start)/s.interval),i);
    for(const v of [a,b])assert.ok(v===null || Number.isFinite(v)&&v>=0&&v<=100);
  });
  assert.match(demo.home(),/href="#monitor"/);
  assert.match(demo.riskMonitor(),/Excluded from comparison/);
});
test('router replay independently verifies the observed header, calls and response',()=>{
  for(const [i,record] of demo.CONTRACT.entries()){
    assert.equal(demo.retryCheck(record).backup,[QWEN,GLM][i]);
    assert.equal(demo.retryCheck(record).matches,true);
    for(const change of [{header:''},{calls:[INK]},{served:INK}]){
      assert.equal(demo.retryCheck({...record,...change}).matches,false);
    }
    Object.assign(demo.routerView,{order:i,played:true});
    assert.ok(demo.routerDemo().includes(record.header));
    assert.equal(record.pct,[100,0][i]);
  }
});
test('failure lab matches study gaps and uses the same primary shock across pools',()=>{
  const {FAILURE:f,STUDY:s,lab,failureLab}=demo;
  assert.match(failureLab(),/Simulate Miner Failure/);
  assert.equal(lab.slot+1,36);
  assert.equal(f.routes.rows.length,288);
  assert.doesNotMatch(JSON.stringify(f),/hotkey|chute_id|instance_id|owners|bearer |cpk_|[a-z0-9]{40}/i);
  s.rows.forEach(([,a,b],i)=>assert.equal(!!f.routes.rows[i],a!=null&&b!=null));
  for(const pool of [f.replay,f.forward]){
    pool.rows.forEach((row,i)=>{
      if(!row)return;
      const pair=f.routes.rows[pool.first+i];
      f.routes.models.forEach((model,j)=>assert.deepEqual(pair[j],row[pool.models.indexOf(model)]));
      for(const [total,one,all] of row)assert.ok(total>0&&total>=all&&all>=one&&one>=0);
    });
  }
  assert.ok((f.start+f.forward.first*f.step)*1000>Date.parse(f.decision));
  lab.phase='down';
  assert.match(failureLab(),/No survivors/);
  lab.phase='restored';
  assert.doesNotMatch(failureLab(),/No survivors/);
});

test('all 28 browser calculations agree with the published Python table',()=>{
  const lines=readFileSync(join(__dirname,'..','docs','v09-results.csv'),'utf8').trimEnd().split(/\r?\n/).slice(1);
  assert.equal(lines.length,28);
  for(const line of lines){
    const [window,shock,name,n,excluded,k,primary,empty,pct,loss,rescue]=line.split(',');
    const stable=window==='stable';
    const pool=demo.FAILURE[stable?'replay':window];
    const d=demo.stressSummary(pool,shock==='largest'?1:2,stable);
    const s=d.results.find(r=>r.strategy===name);
    assert.deepEqual([d.matched,d.excluded,s.models.length,d.primaryEmpty],[+n,+excluded,+k,+primary]);
    assert.equal(+s.emptySlots.toFixed(4),+empty);
    assert.equal(+s.emptyPct.toFixed(2),+pct);
    assert.equal(+s.backupLossPct.toFixed(2),+loss);
    assert.equal(s.rescuePct==null?'':String(+s.rescuePct.toFixed(2)),rescue?String(+rescue):'');
  }
});
test('v0.10 release snapshot pairs all five rules and exposes only aggregate study fields',()=>{
 const file=name=>readFileSync(join(__dirname,'..','demo',name),'utf8');
 const src=file('week-data.js');
 assert.doesNotMatch(src,/chute_id|hotkey|instance_id|started_at|@|bearer|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-/i);
 const ctx={window:{}};
 vm.runInNewContext(src,ctx);
 const {meta,rows,options,trace}=ctx.window.WEEK_DATA;
 assert.equal(meta.planned,672);
 assert.equal(meta.elapsed,meta.recorded+meta.missed+meta.invalid);
 assert.ok(Date.parse(meta.frozen_at)<Date.parse(meta.start));
 assert.equal(Object.keys(options).length,3);
 const csv=file('week.csv').trim().split(/\r?\n/);
 assert.equal(rows.length+1,csv.length);
 for(const [i,r] of rows.entries()){
  const values=csv[i+1].split(',');
  Object.values(r).forEach((v,k)=>assert.equal(typeof v==='number'?Number(values[k]):values[k],v??''));
  assert.ok(r.matched+r.excluded<=meta.elapsed);
  const paired=rows.filter(t=>t.primary===r.primary&&t.shock===r.shock&&t.day===r.day&&t.versions===r.versions);
  assert.equal(new Set(paired.map(t=>t.strategy)).size,5);
  assert.ok(paired.every(t=>t.matched===r.matched&&t.excluded===r.excluded));
 }
 assert.equal(trace.length,30);
 vm.runInNewContext(file('week.js').replace(/init\(\);\s*$/,''),ctx);
 assert.ok(ctx.withinPrice('0.00118','1.18'))
 assert.ok(!ctx.withinPrice('0.00118','1.179999'))
 const recovered=(limit,cap)=>trace.filter(([t,ok])=>ctx.outcome(t,ok,limit,cap)==='ok').length;
 assert.equal(recovered(10000,1288),29);
 assert.ok(recovered(3000,1288)<29);
 assert.equal(recovered(10000,1200),0);
 assert.match(file('index.html'),/week\.html/);
});
