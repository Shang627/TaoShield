# TaoShield v0.5 · Interactive demo

[Try the English demo](https://shang627.github.io/TaoShield/) · [Real pull request](https://github.com/Shang627/TaoShield/pull/1) · [Example app](https://github.com/Shang627/TaoShield-Ticket-Demo)

Select **Run interactive demo**, then **Apply & recheck** and **Simulate miner exit**. Compare both pools, adjust ticket benchmarks, or download the recorded results. No API key is required. The demo runs in the browser with a frozen dataset. The CLI and GitHub Action retain the v0.4 quality gate.

| Recording (UTC) | Scope |
| --- | --- |
| Dec 29, 2026 · PR #1 | Two real CI checks. The interactive repair holds the first snapshot constant. |
| Dec 26–27 · 24 hours | 25 hourly samples, 21 comparable. Simulating the exit of Inkling’s largest miner leaves zero visible instances in 12 original and 0 repaired samples. |
| Dec 29 · 15:36 | Opening snapshot of the 72-hour campaign. 91 of 190 pairs have sufficient evidence. This snapshot does not update automatically. |
| Ticket benchmarks | 120 recorded requests, 114 on-time matches. Historical scores do not establish current eligibility. |

Miner identity overlap measures exposure to one public identity. It does not establish common infrastructure, traffic share, or real outages. See [measurement details](QUALITY.md).

Serve the checked-in static files from the repository root with `python -m http.server 8770 --bind 127.0.0.1 --directory demo`. Run `node --test tests/demo.test.cjs` to check the calculations. With Playwright CLI open on the demo, run `playwright-cli run-code --filename=tests/demo.browser.js` to test the interactions.

`demo/records.js` contains the public replay with miner pseudonyms. Rebuilding with `python scripts/build_demo.py` additionally requires the original local artifacts in `output/pr1/{before,after}/artifact/evidence.json`, `output/watch72/samples/000.json` and `output/v04-cloud/report.json`. Only the contents of `demo/` are deployed.

### Optional Windows observation campaign

With the project installed into `.venv`, run `.\scripts\start72.ps1` once. Task Scheduler samples 20 public Chutes deployments every 15 minutes for 288 slots. Keep Windows signed in, awake and online. Late slots beyond five minutes are skipped. Check `output/watch72/status.md` and `output/watch72/pairs.csv`. Blank percentages indicate insufficient evidence. The collector makes no paid inference calls.

## TaoShield core

发布前检查 Chutes（Bittensor SN64）模型池中哪些组合共用矿工身份，按任务要求、预算与历史实测筛选替代模型。网页、命令行与 GitHub Actions 共用同一套规则。网页默认离线，实时采集只读公开接口，无需密钥，不发起付费推理。

## v0.4 · Reproduce the quality gate

[Standalone app](https://github.com/Shang627/TaoShield-Ticket-Demo) · [Quality policy](examples/quality.json) · [Recorded Inkling results](taoshield/data/inkling.json)

TaoShield scores real Chutes responses to synthetic support tickets and checks the current deployment for each member of a dynamic model pool. Python 3.11+ is required. These commands never send billable inference requests.

```sh
python -m pip install -e ".[test]"
python -m pytest -q tests evaluation/test_run90.py
python -m taoshield replay taoshield/static/quality-example.json
python -m taoshield.ci --mode live --config examples/quality.json --quality-prompt evaluation/prompt.txt --out reports/new-check
```

The replay uses a frozen public snapshot. The live check reads Chutes public metadata, matches each deployment ID and version, checks evidence age, and rejects a changed prompt. A green live result is time-limited. After 168 hours or a version change it must fail closed until matching measurements are recorded and reviewed. Costs are based on platform totals at the displayed precision. The two recorded batches ran at different times.

| Dynamic member | 10 s exact match | End-to-end P95 | Metered total | Last response UTC |
|---|---:|---:|---:|---|
| Inkling 2 Mini | 29/30 | 4,656 ms | $0.0017 | 2026-12-29 10:14 |
| GLM 5.3 Flash | 28/30 | 5,749 ms | $0.0155 | 2026-12-28 13:23 |

**Try a rejection.** Run `python -m taoshield serve --port 8768`, open [the offline quality demo](http://127.0.0.1:8768/?demo=quality), select 调整策略 and change P95 from 6,000 to 5,000 ms. GLM misses the new limit even though shared concentration remains zero. Reopen the demo to reset. The original PR demo and the default `chutes.json` remain infrastructure-only checks. Use `examples/quality.json` and the Action's `quality-prompt` input to require the quality gate.

[Quality methodology / 质量验收说明](QUALITY.md)

## 本机启动

已配置好的 Windows 工作目录可以双击 [start.cmd](start.cmd)。启动脚本依次尝试 8765、8766、8767、8768，遇到正在运行的 v0.4 即复用，遇到空闲端口即启动。默认只绑定回环地址。手动启动的终端按 Ctrl+C 停止服务。

首次在新环境安装需要 Python 3.11 或以上版本。解压后在项目根目录打开 PowerShell，运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\taoshield.exe serve
```

Linux 和 macOS 将上面的可执行路径改为 .venv/bin/python 和 .venv/bin/taoshield。静态网页随 Python 包分发，无需前端构建工具。使用 `serve --port 8766` 可更换本地端口。

## v0.3 原生模型池与 GitHub Actions

打开「原生模型池 → 三模型样例」或在本机地址后加 `/?demo=pool`。前两项通过，第 1 和第 3 项的可见实例却都归在同一个矿工身份下。勾选「只看未通过」，查看建议并复查。将第 3 项换成 GLM 后，同一快照由 2/3 变成 3/3 通过。可复制带 `:latency` 的完整 model，或下载带策略的 chutes.json 供 CI 使用。当前结果不会改写线上配置。

详见 [接入指南](NATIVE.md)、[实时任务配置](chutes.json)、[可复用 Action](action.yml) 和 [仓库工作流](.github/workflows/taoshield.yml)。在解压后的项目根目录运行以下命令即可复现 CI。输出目录须为空或尚未创建。第一条预期退出 1，第二条预期退出 0，第三条取决于当前 Chutes 数据。

```powershell
.\.venv\Scripts\python.exe -m taoshield.ci --mode trial --config examples/native-blocked.json --out output/before
.\.venv\Scripts\python.exe -m taoshield.ci --mode trial --config output/before/suggested.json --out output/after
.\.venv\Scripts\python.exe -m taoshield.ci --mode live --config chutes.json --out output/release
```

## v0.2 主备发布策略演示

1. 在首页点击「高集中样例」。第 60 帧的同一矿工占主模型 2/2、备用 9/10。共同集中度为 90%，超过样例设置的 80%。使用「调整策略」将上限改成 90%，检查边界值。样例也可通过网址后缀 `/?demo=high` 直接访问。
2. 点击「90 次实测复盘」或访问 `/?demo=trial`。严格策略要求零重合，按每次 1,000 输入、200 输出 token 设置目录预算 0.000601 美元。原备用 Qwen 集中度 100%，最低价兼容候选 Gemma 为 93.33%，GLM 为 0% 但超预算。三个方案都不通过，因此不提供替换配置。此复盘把实测前采集的实例快照与同批次结束后的工单结果配对。
3. 仅为演示，手动将目录预算调到 0.00118 美元，点击「应用策略并复查」。当前备用仍然阻断。选择「查看修改建议」可复制或下载完整配置，再点「使用建议并复查」。在相同证据上改用 GLM 后通过，原备用进入候选池。预算写入配置，复查时不会随新备用自动抬升。
4. 试把 P95 上限降到 5,000 ms。GLM 的 P95 为 5,749 ms，当前配置再次阻断。所有修改仅作用于本机检查，不改变 Chutes 路由、不发起付费推理。

### 如何解释策略

对每个共同 hotkey，取其在主、备用各自可见实例中的占比的较小值，再取所有共同身份中的最大值。两侧均可核实时，无交集记为 0%。未知与零分开处理。以同一身份模拟退出，显示三个方案各自留下的实例数和身份数。最低价与低共同依赖对照从可核实且能力匹配、有目录价的候选中选择，允许展示被排除方案，也可能选中同一个模型。只有合格候选能生成建议。

| 配置项 | 含义 |
|---|---|
| `policy.mode` | 默认 `standard` 保留 v0.1 阻断逻辑，候选不能与原主备共享身份。`strict` 将相对主模型的集中度和目录预算同时用于当前备用、候选。 |
| `policy.max_common_pct` | 严格模式的上限，整数 0–100，默认 0。恰好等于上限时允许，双方共用唯一身份始终阻断。 |
| `budget_usd` | 每次调用的目录估价上限。未设置时以备用估价为基准，导出建议时固定该值。 |
| `policy.benchmark` | 默认 `off`。严格模式选 `tickets-v1` 后，按中英文文本客服工单考核备用和候选。主模型未参与 90 次测试。 |
| `policy.min_pass_pct`、`max_p95_ms` | 10 秒内三个字段全部正确的比例下限、P95 总耗时上限，默认 90% 和 6,000 ms。 |
| `policy.max_avg_usd`、`max_age_hours` | 按模型平台计费合计除以请求数的均值上限，默认不限制，复盘样例使用 0.0006 美元。有效期默认 168 小时。 |

上限和样例数值是可调整的产品设置。实测未覆盖、版本或部署 ID 不同、任务不匹配、超期、结果晚于回放时点时不作为合格依据。实测复盘只对绑定时点使用同一批次的事后结果，其他回放以帧时间为准。实测均费根据平台显示精度计算，有舍入误差。零共同集中度不证明硬件或物理隔离。严格模式优先选择集中度低的合格模型，实测启用时再按正确数降序、P95 升序、批次费用升序，随后按身份数降序、目录估价升序和模型 ID 排序。

### 离线复现与配置导出

在项目根目录、已激活的环境中运行。第一和第三条命令预期返回 1，第二和第四条预期返回 0。输出路径须未占用。建议配置用于 `--config`，完整证据包用于 `replay`。两者用途不同。

```powershell
python -m taoshield check --trial
python -m taoshield check --trial --config examples/trial-fixed.json
python -m taoshield check --trial --config examples/trial-budget.json --suggest proposed.json
python -m taoshield check --trial --config proposed.json
```

HTTP 调用 `POST /v1/checks`，传入 `{"high_risk":true}` 或 `{"trial":true}` 读取离线样例。使用响应中的 `check_id` 作为 `base_id`，同一 `frame_id` 加 `analysis.suggestion` 作为 `config` 再次 POST 即可复查。未找到合格替换或已通过时建议为 null。旧规则证据可重新计算，新增字段可能触发差异提示，需复核后再导出。离线结果不会自动放行线上发布。

## 历史样例演示

1. 进入离线样例，确认北京时间 2026-12-27 11:49 的 Inkling 与 Qwen3.5 均满足文本任务要求。打开“查看实例映射”，两侧 12 个可见实例都指向尾号 ntBovj 的身份。
2. 点击“模拟身份退出”，再预览 SN120-I-9B。原主备分别剩余 0/2 和 0/10，候选保留 2/2。切换预览不会改写原配置。
3. 打开“历史回放”，选择 19:49。SN120 的矿工信息接口返回 HTTP 500，证据不足，GLM Flash 仍可进一步测试。依次选择 22:49、23:49 与次日 00:49，检查三个状态的变化。
4. 下载证据包，重新导入。核对时点、模拟身份与排序。若保存值与复算结果不一致，查看“对比差异”。
5. 如需展示能力缺口，从“编辑配置”选择“视频输入不匹配”。备用不满足视频输入条件。回放可见这组模型只有 16/289 个时点可判定。

## 真实推理对照

在主备检查结果页点击「推理实测」，或直接打开[实测页](http://127.0.0.1:8765/#benchmark)。数据来自 2026-12-28 21:18（UTC+8）开始的一次 Chutes 推理批次。30 个中英文模拟工单各调用 3 款模型一次，85/90 次在 10 秒内返回正确结果，平台合计计费 0.0185 美元。此页面只读，无需密钥，不会触发新推理。

选择「仅异常」查看 4 条工单，点击 T19 对比三款模型如何处理仅作背景的订单号。点击模型名查看平台用量，打开「查看预算与依赖」区分实测前的实例快照、按配置估算的单次成本和实际批次计费。历史成绩按完整模型 ID 关联，不影响检查结果。实测数据下载与可重新导入的主备证据包分开提供。

网页数据随包分发。保有原始批次时，可在项目根目录用 `python evaluation/build_web.py` 离线重建 `taoshield/static/inference.json`。脚本核对计划与账单、复用原评分器并只导出指定字段。

## 命令行

以下示例在已激活虚拟环境下使用。也可将 taoshield 替换为 `.\.venv\Scripts\taoshield.exe` 或 `python -m taoshield`。

```powershell
taoshield check
taoshield check --config pool.json --snapshot taoshield/data/sample.json --frame 132 --simulate --candidate sn120/SN120-I-9B-TEE --export demo.json
taoshield replay demo.json
taoshield replay demo.json --frame 228
taoshield check --live --config pool-live.json --export live.json
```

检查结果以 UTF-8 JSON 写入标准输出。退出码 0 表示没有触发阻断条件，仍可能存在共享身份警告。1 表示触发当前策略的阻断条件，默认样例预期为 1。2 表示无法判定、输入错误或导入复算不一致。脚本应先检查退出码再决定是否继续发布。文件已存在时不会覆盖。

[pool.json](pool.json) 对应离线样例的 20 个模型。[pool-live.json](pool-live.json) 只选择两款模型。实时检查需要显式打开，使用公开的模型目录、实例和矿工统计接口。没有付费推理、钱包或密钥。历史 ID 可能退出当前目录。可在网页实时模式填入完整模型 ID，新增候选或清空候选池。每轮总计最多 20 个模型，候选需同时与两侧无可见身份交集。

## 数据与限制

- [内置证据](taoshield/data/sample.json) 来自本项目在 2026-12-27 至 28 日的公开观测。包含 289 个计划时点，284 轮有采集记录。3 个重点模型按 5 分钟采集，20 个模型按小时复核。每对模型的分母只包括共同计划时点。时区为 UTC+8，存储为 UTC。
- 目录在监测前冻结。单次估价用十进制金额，按每百万 token 美元标价折算。未计缓存、重试与实际用量。身份可见性不能证明物理隔离、质量、吞吐量、真实宕机或容灾能力。
- 公开响应年龄或日期偏差达到 300 秒、主备采集起点相差超过 120 秒，或归属不完整时，不据此判定独立。数据不足与整轮缺测分开显示。
- 本机保留最近 12 次检查与最多 120 个预览引用。服务重启后需重新导入已下载的 JSON。锁与冷却时间位于用户目录下的 .taoshield，可用 TAOSHIELD_HOME 指定目录。遇到 429 遵从 Retry-After，缺失时冷却 600 秒。
- 证据包包含模型 ID、任务约束和公开身份。复算能发现保存结果和输入的差异，无法保证第三方提交的原始观测可信。不要向配置或证据包写入私密信息。

## 开发与验证

```powershell
python -m pytest -q tests
python scripts/benchmark.py
```

- `taoshield/models.py` 定义版本化数据模型，`domain.py` 处理依赖、任务能力、模拟、选项排序与时间线，`policy.py` 计算集中度、实测门槛、方案对比及配置建议。
- `service.py` 负责重算和报告，`live.py` 是唯一的外部采集适配器。网页静态文件在 `taoshield/static/`。
- `POST /v1/checks` 接受空对象载入样例，或传入 mode、config 和可选 bundle。实时请求返回 202，可轮询 `GET /v1/checks/{id}`。
- `POST /v1/preview` 接收 check_id、frame_id 和可选 hotkey、candidate，返回 preview_id。使用 `GET /v1/bundles/{preview_id}` 保留完整选择，或对检查 ID 传 frame_id 查询参数导出该时点的原配置。
- `scripts/build_sample.py` 只用于从同级 sn64-lab 原始档案重新生成内置样例。发布包已含生成后的数据，日常使用无需原始档案。
- 单元测试和接口测试断开外网也能运行。基准测试从读取文件到完整证据序列化，共 20 次，取升序第 19 个值。它不包含进程启动、浏览器渲染或实时采集耗时。
