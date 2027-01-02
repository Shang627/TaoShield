'use strict';
function topology(){
 const fixed=ui.fixed, f=fixed?D.fixed:D.pr;
 const y=fixed?GLM:QWEN;
 const p=pair(f,INK,y);
 const mineral=f.models[INK].counts;
 const shared=Object.keys(mineral)[0];
 const others=Object.keys(f.models[y].counts).filter(n=>n!==shared);
 const glowing=fixed?'#5fe4ba':'#ffac67';
 const model=(n,top,color,symbol)=>`<g transform="translate(12 ${top})">
   <rect width="190" height="64" rx="12" fill="#13212b" stroke="#354650"/>
   <rect x="12" y="13" width="38" height="38" rx="10" fill="${color}" fill-opacity=".11"/>
   <g transform="translate(31 32)" stroke="${color}" fill="none" stroke-width="1.9" stroke-linejoin="round">${symbol}</g>
   <text x="62" y="28" class="nodeTitle">${shorten(n)}</text>
   <text x="62" y="46" class="nodeMeta">${sum(f.models[n].counts)} instances</text>
   <circle cx="190" cy="32" r="4.5" fill="${color}" stroke="#14242c" stroke-width="2"/>
 </g>`;
 const edge=(from,to,tone,label,x,y)=>`<path d="M202 ${from} C 298 ${from},278 ${to},377 ${to}" stroke="${tone}" stroke-opacity=".68" stroke-width="1.8" fill="none"/>
 <path d="M202 ${from} C 298 ${from},278 ${to},377 ${to}" stroke="${tone}" stroke-dasharray="3 68" stroke-linecap="round" class="signal" stroke-width="3" fill="none"/>
 <rect x="${x-23}" y="${y-12}" width="46" height="24" rx="7" fill="#0e1b22" stroke="${tone}" stroke-opacity=".4"/><text x="${x}" y="${y+4}" text-anchor="middle" font-size="12" font-weight="600" fill="${tone}">${label}</text>`;
 const miner=(k,y,color,desc,glow)=>`<g transform="translate(402 ${y})">
 ${glow?`<circle r="72" fill="url(#haze)"/><circle r="38" stroke="${color}" stroke-opacity=".3" fill="none" stroke-dasharray="3 5"/>`:''}
 <path d="M0-27 24-13V13L0 27 -24 13V-13Z" fill="#12202a" stroke="${color}" stroke-width="1.7"/>
 <path d="M-11-6 0-12 11-6V6L0 12 -11 6Z M-11-6 0 0 11-6 M0 0V12" fill="${color}" fill-opacity=".13" stroke="${color}" stroke-width="1.7"/>
 <text x="41" y="-3" class="nodeTitle">${k}</text><text x="41" y="15" font-size="12" fill="${color}">${desc}</text></g>`;
 const v=fixed?62:87;
 return `<div class="row diagTop"><div class="mini">${icon('layers')} PR #1 · Topology</div><div class="switch">${button('showOriginal','Before','',`aria-pressed="${!fixed}"`)}${button('showRepair','After','',`aria-pressed="${fixed}"`)}</div></div>
 <svg class="network" viewBox="0 0 550 285" role="img" aria-label="${fixed?'Inkling and GLM have no overlapping miner identities':'Five of five Inkling and nine of ten Qwen instances share a miner'}">
 <defs><radialGradient id="haze"><stop stop-color="${glowing}" stop-opacity=".24"/><stop offset="1" stop-color="${glowing}" stop-opacity="0"/></radialGradient></defs>
 <text x="13" y="21" class="nodeCap">MODELS</text><text x="376" y="21" class="nodeCap">MINER IDENTITIES</text>
 ${edge(76,v,glowing,'5 / 5',274,76)}
 ${fixed?edge(212,151,'#64dbbf','1 / 2',288,181):edge(212,87,glowing,'9 / 10',289,149)}
 ${edge(212,fixed?238:221,'#80aaba',fixed?'1 / 2':'1 / 10',290,fixed?225:218)}
 ${model(INK,44,'#61e2c1',Array.from({length:6},(_,i)=>`<ellipse cx="0" cy="-5" rx="4" ry="7" transform="rotate(${i*60})"/>`).join(''))}
 ${model(y,180,'#bca1ff',fixed?'<path d="M-10-10H10L-10 10H10 M-6-4H-12 M12 4H6"/>':Array.from({length:3},(_,i)=>`<path d="M0-13 9 2 4 2 0-5 -4 2 -9 2Z" transform="rotate(${i*120})"/>`).join(''))}
 ${miner(shared,v,glowing,fixed?'Inkling only':'Shared',true)}
 ${fixed?miner(others[0],151,'#64dbbf','GLM only',false):''}
 ${miner(others.at(-1),fixed?238:221,'#80aaba',fixed?'GLM only':'Qwen only',false)}
 </svg>
 <div class="row diagFoot"><span>Shared concentration</span><strong class="${fixed?'mint':'orange'}">${pct(p.pct)}</strong>${verdict(p.status)}</div>`;
}
function toggleTopology(fixed){
 ui.fixed=fixed;$('#topology').innerHTML=topology();
 $('#topology [aria-pressed="true"]').focus({preventScroll:true});
}
function home(){
 const h=timeline(), valid=h.filter(t=>t.valid), lost=valid.filter(t=>t.beforeLoss).length;
 return `<section class="hero"><div class="heroCopy"><div class="eyebrow"><i></i>Bittensor SN64 <span>/</span> Chutes</div>
 <h1>Two models.<br><em>One shared miner.</em></h1>
 <p>Would both routes fail together? Compare five backup rules across three Chutes models, then replay a timeout on 30 tickets.</p>
 <div class="actions"><a href="./week.html" class="btn primary">${icon('pulse')}Explore the 7-day study</a><a href="#failure" class="btn">${icon('layers')}Open Failure Lab</a><a class="link" href="./week.html#drill">Replay a timeout →</a></div>
 <div class="privacy">${icon('lock')} Interim snapshot · No API key or paid calls</div></div>
 <div class="panel diagram" id="topology" aria-live="polite">${topology()}</div></section>
 <section class="panel v8trial"><div><div class="eyebrow">v0.10 · Prospective study</div><h2>Does the cheaper backup hold up?</h2>
 <p>Choose Inkling, Gemma or Qwen4. Compare the Advisor with the cheapest model that showed zero overlap at selection. Prices, latency and risk are shown together.</p></div>
 <a class="btn" href="./week.html#cost">Compare trade-offs →</a></section>
 <section class="panel v8trial"><div><div class="eyebrow">v0.8 · Historical replay</div><h2>Which backup shared miners with Inkling?</h2>
 <p>Gemma, the cheapest choice, shared a visible miner with Inkling in 139 of 139 matched slots. GLM and DeepSeek shared none. This replay applies later ticket measurements to historical observations.</p></div>
 <a class="btn" href="./advisor.html#strategies">Inspect results →</a></section>
 <div class="v8tools">${button('demo',icon('play')+'Replay PR #1','link')}<a class="link" href="./watch.html">Watch the v0.9 walkthrough · 90s</a></div>
 ${reportPreview()}
 ${independentTrial()}
 ${studyPreview()}
 <section><div class="row sectionTitle"><h2>Evidence at a glance</h2>${button('method','How it’s measured ⓘ','link')}</div>
 <div class="stats">
 <a class="card" href="#analyzer"><div class="row">${icon('grid')}<h3>Pool coverage</h3>${icon('arrow')}</div>
 <strong>20 <small>models</small></strong><div class="bar"><b style="width:${D.watch.valid/190*100}%"></b></div><p>${D.watch.valid} verified pairs · ${D.watch.unknown} unknown</p></a>
 <a class="card" href="#simulator"><div class="row">${icon('layers')}<h3>Simulated pool loss</h3>${icon('arrow')}</div>
 <strong>${lost}<small> / ${valid.length}</small> <span>→</span> <em>0</em><small> / ${valid.length}</small></strong><div class="ticks">${h.map(t=>`<i class="${!t.valid?'':t.beforeLoss?'amberFill':'greenFill'}"></i>`).join('')}</div><p>Hourly samples with no instances left</p></a>
 <a class="card" href="#benchmarks"><div class="row">${icon('pulse')}<h3>Inference benchmarks</h3>${icon('arrow')}</div>
 <strong>120 <small>earlier requests</small></strong><div class="bar"><b style="width:95%"></b></div><p>Original CI benchmark · 4 models × 30 tickets</p></a>
 </div></section>
 <div class="panel story"><div class="row"><div><div class="eyebrow">Pull request #1</div><h2>From blocked to clear</h2></div>${ext(pr,'Inspect the change')}</div>
 <p>One identity covered all 5 Inkling instances and 9 of 10 Qwen instances. Swapping Qwen for GLM removed the visible overlap, within the same $0.00118 per-request budget.</p>
 <div class="split">${[D.pr,D.fixed].map((f,i)=>`<div class="miniCard"><div class="row"><b>${pairName(INK,i?GLM:QWEN)}</b>${verdict(i?'Passed':'Blocked')}</div><p>${date(f.utc)} · ${i?'0%':'90%'} shared</p>${ext(git+'/actions/runs/'+(i?'52478818041':'52478583934'),'View CI run')}</div>`).join('')}</div>
 <small>These are snapshots of visible miner identities. They do not establish physical independence or predict outages.</small></div>`;
}
