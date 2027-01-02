async page => {
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const verify=async(selector,text)=>{
   await page.locator(selector).filter({hasText:text}).first().waitFor({timeout:5000});
   if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow '+selector);
 };
 const origin=page.url().split('#')[0];
 const click=act=>page.click('[data-do="'+act+'"]',{timeout:4500});
 for(const width of [1366,390]){
   await page.setViewportSize({width,height:960});
   await page.goto(origin);
   await verify('.hero','270 real inference');
   await page.locator('.hero a[href="#failure"]').click();
   await verify('#labFrame','Observed counts');
   await verify('#labStats','14.79%');
   await click('flFail');
   await verify('.fl-zero','No survivors');
   await verify('.fl-route:last-child','Backup remains');
   await page.evaluate(()=>window.scrollTo(0,0));
   await page.screenshot({path:'output/playwright/v09-lab-'+width+'.png',fullPage:true});
   await click('flRestore');
   await verify('#labFrame','Restored counts');
   if(await page.locator('.fl-dots .fl-out').count())throw Error('restore failed');
   await page.click('[data-kind="gap"]');
   await verify('#labFrame','Incomplete evidence');
   for(const a of ['flFail','flRestore'])if(await page.isEnabled('[data-do="'+a+'"]'))throw Error('gap enabled');
   await page.click('[data-kind="backup"]');
   await click('flFail');
   await verify('.fl-route:first-child','Backup remains');
   await page.locator('#labRange').press('Home');
   await verify('#labFrame','#001');
   await verify('#labCompare','68.53%');
   await page.click('[data-window="stable"]');
   await verify('#labCompare','61 matched');
   await page.click('[data-window="forward"]');
   await verify('#labCompare','11 matched');
   await verify('.fl-reach','N/A');
   await page.click('[data-shock="2"]');
   await verify('#labStats','25.68%');
   await verify('#labCompare','6.06%');
   await page.click('[data-window="replay"]');
   await verify('#labCompare','26.62%');
   const [f]=await Promise.all([page.waitForEvent('download'),click('flExport')]);
   if(await f.failure()||f.suggestedFilename()!=='taoshield-failure-lab.json')throw Error('export failed');
   await f.saveAs('output/playwright/v09-download-'+width+'.json');
 }
 if(errors.length)throw Error(errors.join(', '));
 return 'Desktop + mobile passed';
}
