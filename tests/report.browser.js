async page => {
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.reload();
 const expect=async(selector,text)=>{
   await page.locator(selector).filter({hasText:text}).first().waitFor({timeout:5000});
   if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow on '+page.url());
 };
 const go=async name=>page.locator('nav a[href="#'+name+'"]').click();
 const checkReview=async()=>{
   await expect('.prReview blockquote','“So yes: that evidence would be enough for me to block the merge under a 0% policy.”');
   await expect('.prReview figcaption','Michael Gasperini (@TheStreamCode)');
   await expect('.prReview a[href="https://github.com/TheStreamCode"]','@TheStreamCode');
   await expect('.prReview p','Michael reviewed the recorded PR #1 in the browser demo under a 0% shared-miner policy. His extension does not use TaoShield.');
   await expect('.prReview a[href="https://github.com/Shang627/TaoShield/pull/1"]','View PR #1');
 };
 for(const width of [390,1366]){
   await page.setViewportSize({width,height:900});
   await go('overview');await expect('.brand','v0.7');await expect('.v7Preview','190 pairs');
   await expect('.independent','Goodluck (Subnet Router)');
   await checkReview();
   await go('evidence');await expect('.receipts','100%');
   await checkReview();
   await expect('.independent blockquote','“Both predictions matched retry behaviour and X-Model-Fallback header.”');
   await expect('.independent','Live failover and production adoption are outside this result.');
   await expect('.independent','Both jobs succeeded in advisory mode');
   for (const path of ['pull/2','actions/runs/52988054473','actions/runs/52988225579']) {
     if(await page.locator('.independent a[href="https://github.com/Goodluckigweze/subnet-router/'+path+'"]').count()!==1)throw Error('Missing third-party evidence '+path);
   }
   const checkRiskBar = async selector=>{
     const color=await page.locator(selector+' .amberFill').first().evaluate(b=>getComputedStyle(b).backgroundColor);
     if(color!=='rgb(255, 173, 106)')throw Error('risk bar color '+color);
   };
   await checkRiskBar('.receipts .bar');
   if(await page.locator('.receipts a[href*="/actions/runs/"]').count()!==2)throw Error('missing runs');
   await go('report');await expect('.daily','Day 1');
   await checkRiskBar('.reportPanel .bar');
   for(const action of ['pairCSV','reportJSON']){
     const [file]=await Promise.all([page.waitForEvent('download',{timeout:5000}),page.locator('[data-do="'+action+'"]').click()]);
     if(await file.failure())throw Error('download failed');
   }
   await page.locator('.rankRow').first().click();await expect('#pairDetails','Coverage');
   if(await page.locator('.heatGrid button').count()!==380)throw Error('missing pair');
   for(const metric of ['overlap','severe','coverage']){
     await page.selectOption('#matrixMetric',metric);
     const colors=await page.locator('.heatGrid button').evaluateAll(btns=>[...new Set(btns.map(b=>b.style.backgroundColor))]);
     if(colors.includes('')||colors.length<3)throw Error('colors '+metric);
     await page.locator('.heatGrid button').first().click();
     await expect('#pairDetails','01 / 02');
     await page.locator('.heatGrid button').first().press('ArrowRight');
     await expect('#pairDetails','01 / 03');
     await page.selectOption('[data-model="j"]','7');await expect('#pairDetails','01 / 08');
   }
 }
 if(errors.length)throw Error(errors.join(' '));
 return {version:await page.locator('.brand').innerText(), status:await page.locator('.intro .badge').innerText(),errors};
}
