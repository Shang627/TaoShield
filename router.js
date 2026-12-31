'use strict';
const routerView={order:0,played:false};
function retryCheck(record){
 const backup=record.order.find(id=>id!==INK);
 const expected=`requested ${INK}, served ${backup}`;
 const matches=record.served===backup && record.header===expected &&
    record.calls.length===2 && record.calls[0]===INK && record.calls[1]===backup;
 return {backup,matches};
}
function routerDemo(){
 const {order,played}=routerView;
 const record=CONTRACT[order], {backup,matches}=retryCheck(record);
 const pass=record.status==='pass',tone=pass?'mint':'orange';
 const upstream='https://github.com/Goodluckigweze/subnet-router/tree/f26781ee2a71be37c3fa3bb5685328afe0136bf9';
 const show=(id,i)=>`<li class="${id===backup?'candidate':''}"><small>0${i+1}</small>
 <b title="${esc(id)}">${esc(shorten(id))}</b>${id===INK?dot('Requested'):id===backup?dot('Retry',pass?'good':'warn'):''}</li>`;
 return `<section class="intro"><div class="eyebrow">SN64 / Chutes adapter</div>
 <div class="row"><h1>Subnet Router replay</h1>${dot('Offline contract test')}</div>
 <p>When Inkling returns a model error, which model gets the retry? Change the catalog order to see how the answer affects shared miner risk.</p></section>
 <div class="split routerGrid">
 <section class="panel block"><div class="mini">${icon('layers')} Model catalog</div>
 <div class="muted mono">GET /v1/chat/models</div>
 <div class="switch orders">${['Original order','GLM first'].map((t,i)=>button('orderPreset',t,'',`data-order="${i}" aria-pressed="${order===i}"`)).join('')}</div>
 <ol class="catalogRows">${record.order.map(show).join('')}</ol>
 <p>For this explicit Chutes request, the router retries the first catalog model that differs from Inkling.</p></section>
 <section class="panel block trace" aria-live="polite">
 <div class="row"><div class="mini">${icon('fork')} TaoShield prediction</div>${verdict(pass?'Passed':'Blocked')}</div>
 <div class="routePath"><div><small>Requested</small><h3>Inkling 2 Mini</h3></div>
 <div class="wire">${icon('arrow')}</div><div><small>Retry</small><h3 class="${tone}">${esc(shorten(backup))}</h3></div></div>
 <div class="row"><span>Shared concentration</span><strong class="${tone}">${pct(record.pct)}</strong></div>
 <div class="bar"><b class="${pass?'greenFill':'amberFill'}" style="width:${record.pct}%"></b></div>
 <p>${pass?'No shared miner was visible for Inkling and GLM in the trial.':'One miner covered every visible instance of both models. Try moving GLM to the front.'}</p>
 <div class="actions">${button('replayRetry',played?'Reset replay':icon('play')+'Replay model error',played?'btn':'btn primary')}${button('switchOrder',order?'Restore original order':'Move GLM first','btn plain')}</div>
 </section></div>
 <section class="panel block receipt" id="retryResult" tabindex="-1">
 <div class="row"><h2>Router response</h2>${played?dot(matches?'Prediction matched':'Mismatch',matches?'good':'warn'):dot('Ready to replay')}</div>
 ${played?`<div class="traceSteps">
 <div><small>01 · Request</small><h3>${esc(shorten(record.calls[0]))}</h3></div>
 <div><small>02 · Simulated HTTP 400</small><h3 class="orange">model unavailable</h3></div>
 <div><small>03 · Served after retry</small><h3 class="mint">${esc(shorten(record.served))}</h3></div></div>
 <div class="miniCard mono">X-Model-Fallback<br><em>${esc(record.header)}</em></div>
 <p>The router retried the request. TaoShield checks the pair independently and never changes the router configuration.</p>`:
 '<p>Replay the recorded POST /v1/chat/completions call to compare the prediction with the router’s X-Model-Fallback header.</p>'}
 <div class="note">${icon('lock')}<div>The upstream router ran locally with two synthetic catalogs and a mock provider. The overlap calculation uses Chutes metadata from ${date(record.observed_at)}. PR #1 used a different snapshot. No paid inference or production traffic is involved.</div></div>
 <div class="actions"><a href="#evidence" class="btn small">Inspect PR #8 →</a>${ext(git+'/releases/download/v0.7.0/TaoShield-v0.7.0-Subnet-Router.zip','Get CI kit','btn small')}
 ${ext(git+'/blob/v0.7.0/docs/v07.md','Action guide')} ${ext(upstream,'Router f26781e')}<a href="#monitor" class="link">View risk monitor →</a></div></section>`;
}
function updateRouter(order,played,focus){
 Object.assign(routerView,{order,played});
 main.innerHTML=routerDemo();
 const target=$(focus);
 target.focus({preventScroll:true});
 target.scrollIntoView({block:'nearest'});
}
Object.assign(actions,{
 orderPreset:b=>updateRouter(Number(b.dataset.order),routerView.played,'.orders [aria-pressed=true]'),
 switchOrder:()=>updateRouter(1-routerView.order,routerView.played,'[data-do="switchOrder"]'),
 replayRetry:()=>updateRouter(routerView.order,!routerView.played,routerView.played?'[data-do="replayRetry"]':'#retryResult')
});
