"""Build a dated, offline v0.8 demo. Export only allowlisted aggregates."""

import json
from datetime import datetime
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT))
import recompare  # noqa: E402
from taoshield import advisor as a, study  # noqa: E402

AS_OF = "2027-01-01T13:22:10+00:00"


def fields(obj, allowed):
    return {k: obj[k] for k in allowed.split()}


def aggregate(e):
    table = fields(e, "matched slots stable excluded planned")
    table["results"] = [
        dict(
            **fields(
                r,
                "strategy models expected_cost_usd shared_expected shared_pct high_pct mean_pct",
            ),
            same_version=fields(r["same_version"], "shared_pct"),
        )
        for r in e["results"]
    ]
    return table


def candidate(r):
    return dict(
        **fields(
            r, "name shared valid shared_pct high_pct last_pct cost issues quality"
        ),
        test=fields(r["test"], "passed n p95") if r["test"] else None,
    )


def generate():
    now = datetime.fromisoformat(AS_OF).timestamp()
    folder = ROOT / "output/watch72"
    refresh = ROOT / "output/v08/refresh"
    trial = recompare.evaluate(refresh, folder, now)
    r, views = a.build(
        folder, study.PRIMARY, a.Limits(), now, mode="balanced", refresh=refresh
    )
    h = trial["replay"]["experiment"]
    f = trial["forward"]["experiment"]
    if (
        r["recorded"],
        len(r["latest"]["eligible"]),
        h["matched"],
        h["stable"],
        f["matched"],
        sum(t["passed"] for t in trial["quality"]),
    ) != (280, 9, 139, 61, 4, 261):
        raise ValueError("Unexpected release snapshot")
    matrix = {
        n: [candidate(x) for x in items]
        for n, items in views["latest"]["matrix"].items()
    }
    report = dict(
        **fields(
            r,
            "as_of recorded final current_available mode tolerance_pp catalog_at last_sample refresh options",
        ),
        selection=fields(r["selection"], "limits primary"),
        experiment=aggregate(h),
        forward=aggregate(f),
        method="Recorded recommendation and exploratory replay. Later benchmarks inform historical eligibility. Forward data is separate.",
        quality=[fields(row, "model passed p95_ms status") for row in trial["quality"]],
    )
    base = a.PoolConfig(
        model=study.PRIMARY + "," + study.REPAIRED,
        policy=a.Policy(mode="strict", benchmark="tickets-v1", max_avg_usd=a.MAX_MEAN),
    ).native_config()
    data = json.dumps(
        dict(
            report=report,
            base=base,
            views=dict(latest=dict(at=views["latest"]["at"], matrix=matrix)),
        ),
        separators=(",", ":"),
        allow_nan=False,
    ).replace("<", "\\u003c")
    if re.search(
        r'(?i)[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}|chute_id|owners|hotkey|instance_id|"observations"|"prompt"|authorization|bearer |cpk_|@',
        data,
    ):
        raise ValueError("Unexpected identifiers in release data")
    page = (ROOT / "taoshield/advisor.html").read_text("utf8")
    page = (
        page[: page.index("function comparison(){")]
        + (ROOT / "scripts/advisor_public.js").read_text("utf8")
        + "\n"
        + page[page.index("function show(name){") :]
    )
    page = (
        page[: page.index("<nav ")]
        + '<nav aria-label="Demo"><a href="./index.html#overview">← Overview</a><button data-page="latest">Advisor</button><button data-page="experiment">Four strategies</button></nav>'
        + page[page.index("</nav>") + 6 :]
    )
    page = (
        page.replace("Original study", "Four strategies")
        .replace("Latest observation window", "Recorded window")
        .replace("270 local requests", "270 requests")
        .replace(" local requests ·", " requests ·")
        .replace(
            "Last 96 slots. Reload this file for updated observations.",
            "Recorded 24 h · Review proposals before use.",
        )
        .replace("DATA.views.selection.matrix", "DATA.views.latest.matrix")
    )
    page = page.replace("Download study ↓", "Download summary ↓").replace(
        "Download '+(view===", "Download sample '+(view==="
    )
    page = page.replace(
        "reset();show(view);",
        """function route(){show(location.hash==='#strategies'?'experiment':'latest')}
for(const b of document.querySelectorAll('nav button'))b.onclick=()=>{location.hash=b.dataset.page==='experiment'?'strategies':'advisor';route()};
window.addEventListener('hashchange',route);
reset();route();""",
    ).replace(
        "$('results').onclick=()=>show('experiment')",
        "$('results').onclick=()=>{location.hash='strategies';route();window.scrollTo(0,0)}",
    )
    return page.replace("/*DATA*/", data)


if __name__ == "__main__":
    (ROOT / "demo/advisor.html").write_text(generate(), encoding="utf8", newline="\n")
