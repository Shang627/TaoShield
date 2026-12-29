# TaoShield v0.3 接入指南

## 1. 把请求的 model 字段交给检查器

使用 [Chutes 的模型池语法](https://chutes.ai/agents/routing/)。下例中只有 `model` 的值用于 Chutes 请求。其余字段是 TaoShield 的本地检查配置。不要复制完整请求、消息、认证头或 API 密钥。

```json
{
  "model": "thinkingmachines/Inkling-2-Mini-TEE,sn120/SN120-I-9B-TEE,Qwen/Qwen3.5-27B-TEE:latency",
  "candidates": ["dealignai/GLM-5.3-Flash-UNCENSORED-TEE"],
  "budget_usd": "0.00118",
  "policy": {"mode": "strict", "max_common_pct": 0}
}
```

- 使用英文逗号分隔 2–20 个 ID，保留原顺序。账户别名请先展开。TaoShield 限制成员和池外候选合计最多 20 个，拒绝重复 ID、相同 chute_id、空项、未知后缀、混用主备字段。
- 无后缀时保留顺序，实际路由还受可用容量影响。`:latency` 和 `:throughput` 均放在整个字符串末尾。两者都不能保证列表第一项一定先服务。
- 所有组合都检查身份分布和任务能力。严格模式下，无后缀时按列表顺序把每对靠后的模型作为备用，检查其预算和可选工单指标。动态策略下，每个成员都要满足这两项限制。默认继承第 2 项目录估价作为上限，生产配置建议明确指定预算。默认用量为 1,000 输入和 200 输出 token。
- 集中度对每个共同身份取其在双方可见实例中占比较小的一侧，再取最大值。0% 只代表该时点未观察到共享身份。不能据此证明物理隔离、流量比例、可用性或自动切换成功率。
- 整池结论以最严重的组合为准。任一组合证据不足为 2，其次策略阻断为 1，全部通过为 0。缺少在用成员会使检查失败。实时目录缺少池外候选时跳过并列明。建议固定首项，逐一尝试用候选替换其余某一项，只输出通过同一快照整池复核的单项替换。保留顺序、预算上限与路由后缀，移出成员进入候选。多处冲突可能没有单项解。
- 在网页上选「编辑模型池」可更改证据来源。离线目录只覆盖已有模型。网页建议仅在原快照复查，发布前重新运行实时检查。内置 90 次推理只用于有对应数据的模型和任务，缺失或过期的实测不能通过 `tickets-v1` 验收。示例 `chutes.json` 只检查实时公开证据、能力与预算，未开启工单门槛。

## 2. 命令行与 API

以下命令在已安装 TaoShield 的 Python 环境中运行。第一条默认读取离线样本。配置文件可通过 `--config` 指定更详细的策略。

```sh
python -m taoshield check --pool 'thinkingmachines/Inkling-2-Mini-TEE,Qwen/Qwen3.5-27B-TEE:latency' --alternative dealignai/GLM-5.3-Flash-UNCENSORED-TEE --strict
python -m taoshield check --config chutes.json --live --export evidence-live.json --suggest suggested-live.json
python -m taoshield replay evidence-live.json
```

网页接口 `POST /v1/checks` 发送 JSON，将上面的配置嵌入 `{"mode":"offline","config":{…}}`。实时请求使用 `"mode":"live"`，返回 202 后轮询 `GET /v1/checks/{check_id}`，直到 completed 或 failed。`GET /v1/bundles/{check_id}` 下载证据。端口以启动时为准。

`analysis.pool.pairs` 是逐对结果，`analysis.decision` 是整池判定，`analysis.suggestion` 是可保存为 chutes.json 的完整建议。`analysis.focus_decision`、主备详情、模拟和历史时间轴仅描述 `timeline_members` 中的前两项。原生池用规则 3.0，原有主备配置保留规则 2.0。不要将单个时点的整池判定解释成历史统计。

## 3. GitHub Actions

在自己的仓库根目录保留源码、测试、evaluation、examples、pyproject.toml、[action.yml](action.yml)、[chutes.json](chutes.json) 和 [.github/workflows/taoshield.yml](.github/workflows/taoshield.yml)。包含隐藏目录 .github，勿提交 .venv、output、密钥或私人请求。推送到启用 Actions 的仓库后，工作流响应 PR、向 main 或 master 推送和手动触发。

| 任务 | 通过条件 |
|---|---|
| Offline regression and repair | 单元测试通过，历史配置准确返回 1，修复后的配置返回 0。离线结果只用于回归。 |
| Live Chutes pool gate | 从公开接口重新采集，严格策略下所有组合通过。接口异常、限流、数据不全、配置不合法或超限均使检查失败。 |

如需约束合并，在目标分支的仓库规则中将 **Live Chutes pool gate** 设为必需检查。工作流本身不修改分支规则，不部署也不提交修复。应审查影响工作流、策略和检查器代码的 PR。建议用独立仓库的可信提交固定检查器版本，避免业务 PR 同时修改检查逻辑。

复用 [Composite Action](https://docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax) 时，下面的步骤适用于根目录含 TaoShield 源码且已 checkout 的 Ubuntu 作业。在其他仓库引用时，将 `./` 换成已发布仓库的 `owner/repo@完整提交哈希`。

```yaml
- name: Check Chutes pool
  id: pool
  uses: ./
  with:
    config: chutes.json
    mode: live
    artifact-name: taoshield-evidence
```

步骤输出 `exit-code`、`verdict`、`source`。查看任务摘要和保存 7 天的附件。`summary.md` 提供逐对表格，`report.json` 提供判定与原因，成功采集时有 `evidence.json` 可导入网页。有可行替换时另含 `suggested.json`。采集前即失败时可能只有错误报告。附件会包含模型 ID、预算以及公开实例身份，按仓库可见范围管理。

本地复现请看 [README](README.md)。每次 `python -m taoshield.ci` 指定不同输出目录，避免历史证据与当前检查混用。`sample` 和 `trial` 均为离线模式。正式工作流固定使用 `live`，仅接受 `policy.mode=strict`。
