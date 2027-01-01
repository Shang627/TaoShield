async page => {
  // Run against the generated local Inkling report for the 2026-12-29 campaign.
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const expect=async(selector,text)=>{
    const loc=page.locator(selector).filter({hasText:text}).first();
    await loc.waitFor({timeout:3500});
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow '+selector);
  };
  const disabled=async()=>{if(await page.locator('#export').isEnabled())throw Error('unexpected export')};
  for(const width of [1366,390]){
    await page.setViewportSize({width,height:940});
    await page.reload();
    await expect('.answer','GLM-5.3');
    await expect('#advice','Version mismatch');
    await expect('#advice','17.05');
    if(await page.locator('#advice tbody tr').count()!==19)throw Error('candidate coverage');
    const [file]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
    if(await file.failure())throw Error('download failed');
    await page.screenshot({path:'output/playwright/advisor-'+width+'.png'});
    await page.fill('#p95','5000');
    await expect('.answer','gemma');
    await disabled();
    await page.fill('#budget','0.00001');
    await expect('.answer','No eligible fallback');
    await disabled();
    await page.locator('#reset').click();
    await page.fill('#accuracy','100');
    await disabled();
    await page.fill('#coverage','101');
    await expect('#advice','Enter a nonnegative budget');
    await page.locator('#reset').click();
    await page.selectOption('#model','google/gemma-4-26B-A4B-it-TEE');
    if(await page.locator('#advice tbody code').filter({hasText:'google/gemma-4-26B-A4B-it-TEE'}).count())throw Error('primary ranked as its own backup');
    await page.locator('#reset').click();
    await page.click('[data-page="latest"]');
    await expect('#advisor','Latest observation window');
    await expect('.answer','No eligible fallback');
    await disabled();
    await page.click('[data-page="experiment"]');
    await expect('.cards','Exact expectation');
    if(await page.locator('.cards figure').count()!==4)throw Error('strategy count');
    await expect('#comparison','Same-version overlap');
    await page.screenshot({path:'output/playwright/strategies-'+width+'.png'});
    await page.click('[data-page="selection"]');
    await expect('.answer','GLM-5.3');
  }
  if(errors.length)throw Error(errors.join(' '));
  return {phase:await page.locator('#phase').innerText(),errors};
}
