# TaoShield

**Catch shared miner dependencies before merge and watch the pool after release.**

### v0.10 · Seven-day study and timeout drill

[Explore the interim study](https://shang627.github.io/TaoShield/week.html) · [Replay 30 timeouts](https://shang627.github.io/TaoShield/week.html#drill) · [Download the pilot kit](https://github.com/Shang627/TaoShield/releases/download/v0.10.0/TaoShield-v0.10.0-Pilot.zip) · [Offline demo](https://github.com/Shang627/TaoShield/releases/download/v0.10.0/TaoShield-v0.10.0-English-Demo.zip)

Compare five fixed strategies on Inkling, Gemma and Qwen4. The public snapshot shows the collection cutoff. All three Advisor groups chose GLM, so the groups share a backup. No uptime claim follows from the simulations.

From this checkout with Python 3.11+, install with `python -m pip install -e .`. Try a read-only repair review and a loopback timeout drill.

```sh
python -m taoshield pilot --config examples/pr1/pool.json --snapshot examples/pr1/before.json
python -m taoshield drill
```

The pilot compares both routes on one snapshot. Add `--latest` to check the proposal against current public metadata. The drill replays historical ticket responses after an injected local timeout. Neither command sends inference requests. [Pilot and experiment guide](docs/v010.md).

On the collecting PC, run `python -m taoshield week` and open `output/v10/index.html`. Compare five frozen strategies across three primaries. The public timeout drill uses the later ticket refresh. The default CLI replays the earlier packaged batch.

### v0.9 · Failure Lab

[Open Failure Lab](https://shang627.github.io/TaoShield/#failure) · [Watch the 90-second walkthrough](https://shang627.github.io/TaoShield/watch.html) · [Download the offline demo](https://github.com/Shang627/TaoShield/releases/download/v0.9.0/TaoShield-v0.9.0-English-Demo.zip)

Select **Simulate Miner Failure** in the opening snapshot. Restore the snapshot and compare four backup rules across identical removals.

Removing the largest Inkling miner from each matched snapshot left both Inkling and Qwen empty in 38 of 257 slots. Pairing Inkling with GLM left zero such slots. These are simulated instance counts. All four strategies tied on full losses in the small follow-up under the same scenario.

[Methods and limitations](docs/v09.md) · [28 results](docs/v09-results.csv) · Recompute offline with `python scripts/build_failure.py --from-demo`.

### v0.8 · Fallback Advisor

[Try the English Advisor](https://shang627.github.io/TaoShield/advisor.html) · [Compare four strategies](https://shang627.github.io/TaoShield/advisor.html#strategies) · [Run the demo offline](demo/advisor.html)

Choose a primary and set a budget, P95, accuracy and coverage limits. Switch between **Lowest risk**, **Balanced** and **Lowest cost** to see why the recommendation changes. A missing or shared last observation blocks configuration export.

Nine backups completed 270 real Chutes requests on synthetic tickets. In a retrospective replay, the cheapest choice shared a visible miner with Inkling in 139 of 139 matched slots. GLM and DeepSeek each shared none. The replay uses later quality measurements. The demo separates subsequent observations and includes a same-version check. Visible overlap cannot establish outage probability.

After the first 24 hours of a local watch72 campaign, run `python -m taoshield advisor` and open `output/v08/advisor/index.html`. The offline page separates the historical replay from the latest evidence. [Method, config export and limitations](docs/v08.md).

For a completed local ticket refresh, run `python -m taoshield advisor --refresh output/v08/refresh --mode balanced --out output/v08/modes`. Open `output/v08/modes/index.html` to compare Lowest risk, Balanced and Lowest cost. The default balanced allowance is zero percentage points.

### v0.7 · Subnet Router and the 72-hour study

The [dedicated GitHub Action](actions/subnet-router/action.yml) resolves the first Chutes retry from catalog order. Start with an advisory check and inspect the downloadable report. [Pilot kit and live configuration](docs/v07.md).

Run `python -m taoshield study --follow` alongside an existing local watch72 campaign. Open `output/v07/study/index.html` for matched comparisons, a 190-pair heatmap, coverage and CSV downloads.

**Explore v0.7 online** · [PR #8 evidence](https://shang627.github.io/TaoShield/#evidence) · [72-hour report](https://shang627.github.io/TaoShield/#report) · [190-pair heatmap](https://shang627.github.io/TaoShield/#heatmap). The public report combines the two fallback traces with aggregate counts. The full observation files stay local.

### Independent verification by Subnet Router

> “Both predictions matched retry behaviour and X-Model-Fallback header.”
>
> — Goodluck (Subnet Router)
>
> Goodluck tested the first fallback offline on Subnet Router f26781e with a synthetic catalog, mocked responses and a historical snapshot. Live failover and production adoption are outside this result.

In a separate trial on [Subnet Router PR #2](https://github.com/Goodluckigweze/subnet-router/pull/2), Goodluck ran the [pinned v0.7.0 Action](https://github.com/Shang627/TaoShield/tree/8178b4e6d0f6b9813775add51d68281f60b8eea1/actions/subnet-router) on two synthetic catalog orders using the same historical snapshot.

| First retry | Shared miner concentration | Policy verdict | GitHub job |
| --- | ---: | --- | --- |
| Inkling → Qwen | 100% | Blocked | [Succeeded · run 1](https://github.com/Goodluckigweze/subnet-router/actions/runs/52988054473) |
| Inkling → GLM | 0% | Pass | [Succeeded · run 2](https://github.com/Goodluckigweze/subnet-router/actions/runs/52988225579) |

Both jobs succeeded because `enforcement: warn` makes the check advisory. The trial stayed on a test branch and used no provider key. [Compare with TaoShield’s enforced check](https://shang627.github.io/TaoShield/#evidence).

### Browser demo review

> “So yes: that evidence would be enough for me to block the merge under a 0% policy.”
>
> — Michael Gasperini ([@TheStreamCode](https://github.com/TheStreamCode))
>
> Michael reviewed the recorded [PR #1](https://github.com/Shang627/TaoShield/pull/1) in the [browser demo](https://shang627.github.io/TaoShield/#overview) under a 0% shared-miner policy. His extension does not use TaoShield.

### Continuous monitoring

Install this checkout with `python -m pip install .` and run the following from the repository root.

```sh
python -m taoshield monitor --config chutes.json --out output/watch --interval 900
```

Open `output/watch/index.html` locally. The monitor tracks changes, missing observations and recovery, with replayable evidence and a rolling event log. Ctrl+C stops it. [Monitor guide and Subnet Router adapter](docs/monitor.md) · [Offline integration example](examples/subnet-router/).

The [risk monitor](https://shang627.github.io/TaoShield/#monitor) compares matched 15-minute observations. [Subnet Router replay](https://shang627.github.io/TaoShield/#router) lets you switch catalog order and verify the recorded retry header. The v0.9 video demonstrates the offline stress test.

[Try the interactive demo](https://shang627.github.io/TaoShield/) · [Watch the 90-second walkthrough](https://shang627.github.io/TaoShield/watch.html) · [Inspect PR #1](https://github.com/Shang627/TaoShield/pull/1) · [中文指南](README.zh-CN.md)

Two models can depend on the same miner. In [our original check](https://github.com/Shang627/TaoShield/actions/runs/52478583934), one public miner identity accounted for **5 of 5 Inkling instances and 9 of 10 Qwen instances**. The pull request failed. Replacing Qwen with GLM reduced observed overlap from **90% to 0%** and [the next check passed](https://github.com/Shang627/TaoShield/actions/runs/52478818041).

TaoShield reads public Bittensor subnet 64 (Chutes) metadata, checks each pair against your policy and tests replacement candidates against the same snapshot. You decide whether to apply a change.

[![TaoShield shows which Chutes instances share a miner, with the original PR blocked at 90%](demo/overview.png)](https://shang627.github.io/TaoShield/)

## Try it in a browser

1. Open the [demo](https://shang627.github.io/TaoShield/) and click **Run interactive demo**. The original pool fails the dependency check.
2. Select **Apply & recheck**. GLM removes visible overlap but raises the estimated partner cost from $0.000601 to $0.00118 per request at 1,000 input and 200 output tokens.
3. In [Failure Simulator](https://shang627.github.io/TaoShield/#simulator), compare the original and repaired pools. Simulating the same miner exit leaves 1 of 15 instances in the original pool and 2 of 7 in the repair.
4. In [Benchmarks](https://shang627.github.io/TaoShield/#benchmarks), lower maximum P95 from 6,000 to 5,000 ms. GLM's recorded P95 of 5,749 ms now fails your policy.

The browser runs on frozen observations. No sign-in, API key or paid inference is required. For local playback, run `python -m http.server 8770 --bind 127.0.0.1 --directory demo` from the repository and open [localhost](http://127.0.0.1:8770/).

## Reproduce the real pull request

Use Python 3.11+ and Git. Start in a fresh folder. Package installation needs internet access. The replay itself works offline.

```sh
git clone --depth 1 --branch v0.10.0 https://github.com/Shang627/TaoShield.git
cd TaoShield
python -m venv .venv
```

Activate with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell. Then run

```sh
python -m pip install .
python scripts/quickstart.py
```

Expect three lines followed by the repaired Chutes model string.

```text
PR #1 original              BLOCK   90% shared
Repair on same snapshot     PASS     0% shared
PR #1 follow-up             PASS     0% shared
```

The script generates a repair in a temporary directory, checks it against [the initial recording](examples/pr1/before.json) and verifies that the suggested pool matches [the follow-up recording](examples/pr1/after.json). The two CI runs were captured on Dec 29, 2026. The older `--trial` example uses different evidence.

## Check your own pool

Copy [chutes.json](chutes.json) to `my-pool.json`. Replace `model` with the comma-separated IDs from your application and set your own budget and candidates. An optional `:latency` or `:throughput` suffix applies to the entire list. Keep API keys, prompts and request bodies out of the configuration.

```sh
python -m taoshield check --config my-pool.json --live --export evidence.json --suggest suggested.json
python -m taoshield replay evidence.json
```

Use new filenames on every run. TaoShield writes a suggestion only when it finds an eligible replacement. The CLI emits JSON. Inspect `analysis.pool.pairs`, `analysis.decision` and `analysis.suggestion`. The live command queries public metadata and sends no inference requests.

| Exit | Decision | What to do |
| --- | --- | --- |
| 0 | Pass | Review the evidence before deploying. |
| 1 | Block | Inspect the policy violation and test a proposed repair. |
| 2 | Unknown | Resolve missing, stale or inconsistent evidence, or fix the input. |

## Add a pull request check

Commit your `chutes.json` to your app and save this as `.github/workflows/taoshield.yml`. The [standalone ticket app](https://github.com/Shang627/TaoShield-Ticket-Demo) demonstrates a separate repository consuming the Action.

```yaml
name: TaoShield
on: pull_request
permissions:
  contents: read
jobs:
  pool:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: Shang627/TaoShield@a2a5025039387b313f773b18de684e6bde07c5ea # v0.9.0, pinned CI example
        with:
          config: chutes.json
          mode: live
```

Make the job a required status check if you want a failing result to prevent merging. The [Action](action.yml) saves an evidence artifact. The default example checks public identities, capabilities and cost. To also require task quality, see the [quality configuration](examples/quality.json), [system prompt](evaluation/prompt.txt) and [successful external workflow](https://github.com/Shang627/TaoShield-Ticket-Demo/actions/runs/52500381402). Pass the matching prompt path as `quality-prompt`. Deployment, version, prompt and measurement age must match the policy. The example allows 168 hours, so the recorded batch can expire.

## Evidence and limits

For each shared miner identity, take the smaller of its two shares of visible active, verified instances. The largest such value is the pair’s shared concentration. For example, `min(5/5, 9/10) = 90%`. The whole pool inherits its worst pair result. Insufficient evidence takes precedence.

| Evidence | Finding | Interpretation |
| --- | --- | --- |
| [24-hour replay](https://shang627.github.io/TaoShield/#simulator) | Of 25 hourly observations, 21 were comparable. The original pair lost all instances in 12 simulations and the repair in 0. | Each simulation removes Inkling’s largest miner. Four incomplete observations are excluded. These counts cannot estimate outage probability. |
| [20-model catalog](https://shang627.github.io/TaoShield/#analyzer) | 91 of 190 pairs were comparable. 99 had insufficient evidence. | Frozen opening snapshot of the 72-hour study, Dec 29 at 15:36 UTC. |
| [Ticket tests](https://shang627.github.io/TaoShield/#benchmarks) | 114 of 120 real responses matched all three fields within 10 seconds. | Four models each handled 30 synthetic support tickets in two batches. This is a task-specific measurement. |

Miner identities tell us about visible concentration. Zero overlap cannot establish physical independence, traffic distribution or failover success. This tool does not route requests or change a live deployment.

## Development

```sh
python -m pip install -e ".[test]"
python -m pytest -q tests evaluation/test_run90.py
node --test tests/demo.test.cjs
```

- [Architecture and data flow](docs/architecture.md) · [English quickstart script](scripts/quickstart.py) · [Demo calculations](demo/engine.js)
- [Native pool reference in Chinese](NATIVE.md) · [Quality methodology in Chinese](QUALITY.md) · [Campaign and site build](docs/reproduction.md)
- [Release v0.9.0](https://github.com/Shang627/TaoShield/releases/tag/v0.9.0) · [Video download](https://shang627.github.io/TaoShield/walkthrough.mp4) · [English captions](demo/english.srt)

Built for the 2026 Bittensor Global Hackathon, Track 2, Developer Tools & Infrastructure.

## License

[MIT](LICENSE) applies only to original TaoShield code. See [scope and exclusions](NOTICE.md) for data, media, documentation and third-party materials.
