const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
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
