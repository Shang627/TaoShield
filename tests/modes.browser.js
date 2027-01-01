async page => {
  // Local watch72, first two forward slots, refreshed nine-model batch.
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const check=async(selector,value)=>{
    await page.locator(selector).filter({hasText:value}).first().waitFor({timeout:3000});
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow');
  };
  const select=async key=>page.click('[data-mode="'+key+'"]');
  const download=async()=>{
    const [file]=await Promise.all([page.waitForEvent('download'),page.click('#export')]);
    if(await file.failure())throw Error('download');
  };
  for(const w of [1366,390]){
    await page.setViewportSize({width:w,height:1040});await page.reload();
    await check('#scope','270 local requests');
    await check('.answer','DeepSeek');
    await check('#advice','29.7%');
    await check('[data-mode="balanced"][aria-pressed="true"]','DeepSeek');
    await page.screenshot({path:'output/playwright/modes-'+w+'.png'});
    await download();
    await select('cost');await check('.answer','gemma-4-26B');
    if(await page.isEnabled('#export'))throw Error('shared fallback');
    await select('risk');await check('.answer','GLM-5.3');await download();
    await select('balanced');await page.fill('#tolerance','100');
    await check('.answer','gemma-4-26B');
    await page.fill('#tolerance','101');await check('#advice','whole allowance');
    await page.click('#reset');await page.fill('#accuracy','100');
    await check('.answer','DeepSeek');await page.fill('#p95','4000');
    await check('.answer','Qwen3.6');await page.fill('#budget','0.00001');
    await check('.answer','No eligible fallback');
    await page.click('#reset');await page.click('[data-page=selection]');
    await check('.answer','GLM-5.3');if(await page.isVisible('#preferences'))throw Error('historical controls');
    await page.click('[data-page=experiment]');await check('#comparison','2 eligible backups');
    await page.click('[data-page=latest]');await check('.answer','DeepSeek');
  }
  if(errors.length)throw Error(errors.join(' '));return 'Passed: both widths and both downloads';
}
