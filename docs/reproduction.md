# Reproduce the demo and campaign

Serve the checked-in static files from the repository root with `python -m http.server 8770 --bind 127.0.0.1 --directory demo`. Run `node --test tests/demo.test.cjs` to check the calculations. With Playwright CLI open on the demo, run `playwright-cli run-code --filename=tests/demo.browser.js` to test the interactions.

`demo/records.js` contains the public replay with miner pseudonyms. Rebuilding with `python scripts/build_demo.py` additionally requires the original local artifacts in `output/pr1/{before,after}/artifact/evidence.json`, `output/watch72/samples/000.json` and `output/v04-cloud/report.json`. Only the contents of `demo/` are deployed.

### Optional Windows observation campaign

With the project installed into `.venv`, run `.\scripts\start72.ps1` once. Task Scheduler samples 20 public Chutes deployments every 15 minutes for 288 slots. Keep Windows signed in, awake and online. Late slots beyond five minutes are skipped. Check `output/watch72/status.md` and `output/watch72/pairs.csv`. Blank percentages indicate insufficient evidence. The collector makes no paid inference calls.
