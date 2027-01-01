async page => {
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const verify=async(selector,text)=>{
   await page.locator(selector).filter({hasText:text}).first().waitFor({timeout:6000});
   if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow '+selector);
 };
 const origin=page.url().split('#')[0];
 for(const width of [1366,390]){
   await page.setViewportSize({width,height:960});
   await page.goto(origin);
   await verify('.hero','270 real inference');
   await page.screenshot({path:'output/playwright/v08-home-'+width+'.png'});
   await page.locator('.hero a[href="./advisor.html"]').click();
   await verify('.answer','DeepSeek');
   await verify('#scope','270 requests');
   await page.click('[data-mode="cost"]');
   if(await page.isEnabled('#export'))throw Error('unsafe export');
   await page.click('[data-mode="risk"]');await verify('.answer','GLM-5.3');
   await page.click('[data-mode="balanced"]');
   await verify('#advice','29.7%');
   const [f]=await Promise.all([page.waitForEvent('download'),page.click('#export')]);
   if(await f.failure())throw Error('download');
   await page.click('#results');
   await verify('[data-study="replay"]','74.02%');
   await verify('[data-study="forward"]','66.67%');
   await verify('#comparison','139 matched');
   await page.screenshot({path:'output/playwright/v08-strategies-'+width+'.png'});
   await page.click('nav a');
   await verify('.hero','270 real inference');
   await page.locator('.hero a[href*=strategies]').click();
   await verify('[data-study="replay"]','95.68%');
   await page.click('[data-page="latest"]');await verify('.answer','DeepSeek');
   for(const route of ['report','heatmap','router','monitor','evidence','benchmarks','analyzer','simulator']){
     await page.goto(origin+'#'+route);
     await page.locator('nav [aria-current=page][href="#'+route+'"]').waitFor();
     await verify('main','');
   }
 }
 if(errors.length)throw Error(errors.join(' '));
 return 'Verified homepage, both Advisor entries, exports, eight prior routes and two viewport widths';
}
