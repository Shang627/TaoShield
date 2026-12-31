async page => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.reload();
  await page.locator('#heat button').first().waitFor({timeout:5000});
  for(const width of [1360,390]) {
    await page.setViewportSize({width,height:810});
    if (await page.locator('#heat button').count() !== 380) throw Error('incomplete matrix');
    const colors = await page.locator('#heat button').evaluateAll(buttons =>
      [...new Set(buttons.map(b => b.style.backgroundColor))]);
    if (colors.includes('') || colors.length < 3) throw Error('missing heatmap colors');
    await page.locator('#metric').selectOption('coverage_pct');
    await page.locator('#heat button').first().click();
    if (!/valid/.test(await page.locator('#detail').innerText())) throw Error('missing pair');
    if (await page.locator('#ranking button').count()) await page.locator('#ranking button').first().click();
    await page.locator('#scrub').press('Home');
    if (!(await page.locator('#reading').innerText()).includes('Slot 1 ')) throw Error('scrub');
    if (await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth)) throw Error('overflow at '+width);
  }
  if (errors.length) throw Error(errors.join(' '));
  return 'Desktop and mobile study checks passed';
}
