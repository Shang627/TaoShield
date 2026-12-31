# Continuous monitoring and Subnet Router

Run from the checkout with Python 3.11 or later. Install with `python -m pip install .`. Explore the [English risk monitor](https://shang627.github.io/TaoShield/#monitor) and [Subnet Router replay](https://shang627.github.io/TaoShield/#router).

## Watch a production pool

```sh
python -m taoshield monitor --config chutes.json --out output/watch --interval 900
```

Open `output/watch/index.html` locally. Stop with Ctrl+C. Omit the interval for a single check, or append `--count 4` to stop after four starts. The interval accepts 60 to 86400 seconds. Use one process per output directory. For an external scheduler, call the single-check form every 15 minutes. A slow iteration never creates parallel checks or a backlog.

Use the native Chutes `model` field, strict policy and an explicit `budget_usd`. Each tick rereads the configuration, fetches fresh public metadata and checks all pairs. No credentials, paid prompts, messaging service or write access to the router are required. Optional recorded quality gates expire and can cause unknown results. Run the existing PR Action for application prompt verification. The monitor does not read your application prompt.

- Standard output has one JSON result per tick. Standard error announces transitions. A single check or finite loop exits with the last result, 0 for pass, 1 for blocked or 2 for unknown. Interrupted foreground loops exit with 130. Always inspect history for earlier incidents.
- `latest.json` includes observation time, per-pair concentration, reason codes, any suggested replacement and a link to evidence when available. Check the source and the `valid_until` heartbeat deadline before acting. That deadline is 1.5 intervals from the last completed check. It is not a guarantee that the pool remains safe.
- `history.json` is the authoritative last 288 checks. `alerts.jsonl` contains changes within that window, including the initial baseline. The newest 24 available evidence bundles can be replayed with `python -m taoshield replay PATH_TO_JSON`. Reports contain model identifiers and public miner identities. Keep the output directory local.
- A continuing block does not repeatedly announce the same incident. A changed failing pair, different dominant shared identity, or crossing 80% concentration can generate its own event. The 80% marker is descriptive. Your configured policy determines the actual verdict.
- An unknown result never clears a block. Evidence restoration and policy recovery have separate events. A changed configuration starts a new baseline. A long pause produces a gap event on the next check. Only the latest status is authoritative within its observation window.
- A missing model, incomplete assignment, HTTP failure or local collector conflict can yield unknown. Separate schedules using the same local collector lock. No previous measurements are substituted. A storage or locking failure stops monitoring. Local alerts do not send external notifications.

## Audit an explicit Subnet Router retry

The adapter targets [Goodluckigweze/subnet-router at f26781e](https://github.com/Goodluckigweze/subnet-router/tree/f26781ee2a71be37c3fa3bb5685328afe0136bf9). See [the chat handler](https://github.com/Goodluckigweze/subnet-router/blob/f26781ee2a71be37c3fa3bb5685328afe0136bf9/router/app.py) and [the fallback selector](https://github.com/Goodluckigweze/subnet-router/blob/f26781ee2a71be37c3fa3bb5685328afe0136bf9/router/providers.py). This is independently tested compatibility. No external adoption or endorsement is implied.

```sh
python -m taoshield monitor --config examples/subnet-router/policy.json --router-url http://127.0.0.1:8090 --out output/router-live --interval 900
```

Use a trusted HTTPS origin or local loopback. Supply no token, query, fragment or path. The adapter reads only `GET /v1/chat/models` at that origin. It requires provider chutes, subnet 64 and a nonempty ordered catalog. The router must have completed its own probe. Its endpoint lacks a probe timestamp. Even stable responses cannot prove catalog freshness.

The first configured model is the explicit requested ID. The second and any candidates are permitted review alternatives. The inspected backup comes from the first different catalog entry, even if that entry is outside the review alternatives. Only configured alternatives still present in the router catalog can be recommended. The adapter reads the catalog again after sampling and reports unknown if the selected pair or eligible alternatives changed. The comparison does not cover blank requests, requests to other providers, non-model errors or provider-level fallback. TaoShield never edits the router. A recommended replacement needs an explicit routing change and a new check.

### Reproduce without keys

```sh
python -m taoshield monitor --trial --router-catalog examples/subnet-router/models.json --config examples/native-blocked.json --out output/router-trial
```

Expect exit 1. This uses a synthetic order and the bundled trial snapshot (100% overlap). PR #1 used a different snapshot (90%). The suggested GLM model passes the trial rules. Offline and live histories must stay separate.

For a cross-repository contract test, use a trusted local checkout of the pinned revision above. The optional test executes its Python code. Upstream source is not bundled.

```sh
python -m pip install ".[test]"
python -I scripts/verify_subnet_router.py ../subnet-router --out output/router-contract
```

Use a fresh output folder. The test exercises the real router's ASGI catalog and chat endpoints with background probes disabled. An in-memory mock returns a model error for the primary, then accepts the second request. The test compares the retry calls, reply model and X-Model-Fallback header against TaoShield for two synthetic catalog orders. It checks a blocked result and a recovery. No inference request reaches a provider.

## Follow the existing 72-hour study

```sh
python -m taoshield.campaign --follow
```

Requires the existing `output/watch72/plan.json` and sample files generated by the 72-hour collector. Omit `--follow` to rebuild once. Open `output/v06/campaign/index.html` for the matched comparison and click either pool for its events. The follower reads local samples every 30 seconds and exits on the last slot, at the plan deadline, or when a file named `STOP` exists in its output folder. Remove the stop marker before restarting. Re-running rebuilds the history from the available samples. It does not install a startup task or resume automatically after reboot.

This study recomputes miner concentration only. It excludes missing or uncertain ownership, missing slots and pairs observed more than 120 seconds apart. It cannot infer actual outage probability or physical separation. The separate live monitor above also checks capabilities, budget and optional recorded quality requirements.

### Refresh the English demo

Run `python scripts/build_study.py` after the local follower updates both histories. It validates this study’s model pairs and time grid, then writes `demo/study.js` with the study schedule and three values per slot (Unix time, original percentage, repaired percentage). A missing value remains `null`. Only matched slots contribute to comparative counts. The site displays the last published slot on page load. Time windows end at that slot.

The offline test above also produces `output/router-contract/contract.js`. Copy it to `demo/contract.js` after verifying the pinned checkout. The replay compares the first distinct model in each catalog with the recorded calls, response model and header. The browser makes no inference requests. Serve `demo/` as static files, keeping the v0.6 video, player, cover and English captions together. The video preserves day one of the study while the dashboard can include later observations.
