# How TaoShield reaches a decision

The CLI and GitHub Action run the same Python policy. The English site replays recorded examples with a smaller JavaScript implementation.

| Stage | Implementation | Output |
| --- | --- | --- |
| Configuration | [models.py](../taoshield/models.py) | Ordered or dynamic pool, candidates, budget and policy |
| Public metadata | [live.py](../taoshield/live.py) | Chutes deployments, versions, instance status and ownership observations |
| Evaluation | [domain.py](../taoshield/domain.py) and [policy.py](../taoshield/policy.py) | Pairwise exposure, task constraints, budget and proposed replacement |
| Quality | [quality.py](../taoshield/quality.py) | Recorded task results for matching deployments, subject to freshness and threshold checks |
| Integration | [ci.py](../taoshield/ci.py) and [action.yml](../action.yml) | Decision, process exit code and evidence artifact |
| Replay | [storage.py](../taoshield/storage.py) and [service.py](../taoshield/service.py) | Saved observations and differences from recomputing a decision |

An ordered pool treats the later model in each pair as the fallback. Dynamic routing can select any member, so the strict policy checks every member for budget and optional quality. TaoShield keeps the first model in place, tries one replacement at a time and rechecks the whole pool against the same observations. Multiple conflicts can leave no single-model fix.

## Local API

Run `python -m taoshield serve --port 8765` for the local Chinese interface and HTTP API. POST a JSON object with `mode` set to `offline` and `config` set to the contents of [chutes.json](../chutes.json) to `http://127.0.0.1:8765/v1/checks`. For `live`, poll `GET /v1/checks/{check_id}` and retrieve a completed evidence file from `GET /v1/bundles/{check_id}`.

## English replay

[records.js](../demo/records.js) holds recorded data with pseudonymous miner labels. [engine.js](../demo/engine.js) computes the maximum shared concentration, simulates removal of one identity and rescores historical batches. The interactive analyzer evaluates overlap only. Run the Python gate for a current release decision. The public site never sends model strings to a backend.
