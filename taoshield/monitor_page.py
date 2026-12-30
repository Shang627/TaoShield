"""Offline, self-contained view of an individual monitor's rolling history."""

from html import escape


def render(rows):
    r = rows[-1]
    trial = "trial" in r["source"]
    router = r["source"].startswith("router")
    campaign = r["source"] == "campaign"
    series = []
    for entry in reversed(rows):
        if entry["scope"] != r["scope"]:
            break
        series.append(entry)
    series.reverse()
    counts = {
        s: sum(i["status"] == s for i in series) for s in ("pass", "blocked", "unknown")
    }

    def badge(status):
        return f'<b class="{escape(status)}">{escape(status.upper())}</b>'

    def stamp(s):
        return escape(s[:19].replace("T", " ")) + " UTC"

    def percent(value):
        return "—" if value is None else f"{value:g}%"

    def event(x):
        return escape(", ".join(s.replace("_", " ") for s in x["events"]) or "—")

    def bar(x):
        points = [p["pct"] for p in x["pairs"] if p["pct"] is not None]
        peak = percent(max(points)) if points and x["status"] != "unknown" else "—"
        title = (
            f"{stamp(x['checked_at'])} · {escape(x['status'])} · {peak} · {event(x)}"
        )
        return f'<i class="{escape(x["status"])}" title="{title}"></i>'

    pair_rows = "".join(
        f"<tr><td>{escape(p['left'])}<br>{escape(p['right'])}</td>"
        f"<td>{percent(p['pct'])}</td><td>{badge(p['status'])}</td>"
        f"<td>{escape(', '.join(p['reasons']) or '—')}</td></tr>"
        for p in r["pairs"]
    )
    if not pair_rows:
        pair_rows = (
            '<tr><td colspan="4">No usable observation · '
            + escape(r["error"])
            + "</td></tr>"
        )
    events = "".join(
        f"<tr><td>{stamp(x['checked_at'])}</td><td>{badge(x['status'])}</td>"
        f"<td>{event(x)}</td><td>{escape(x.get('error') or x.get('model', ''))}</td></tr>"
        for x in reversed(rows)
        if x["events"]
    )
    change = r.get("change")
    action = (
        "Review a possible replacement under the same policy · " + escape(change["new"])
        if change
        else "Review the policy and refresh the evidence before deploying."
        if r["status"] != "pass"
        else "All checked pairs met the configured policy at observation time."
    )
    if campaign:
        action = "Observation only · Checks visible miner overlap. No cost, quality or release approval."
    links = '<a href="latest.json">Latest JSON</a> · <a href="alerts.jsonl">Events</a>'
    if r.get("evidence"):
        links += ' · <a href="' + escape(r["evidence"]) + '">Replay evidence</a>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TaoShield · Pool monitor</title>
{STYLE}
</head><body><main>
{header(r, trial, router, links, campaign, action, stamp, badge)}
<section><div class="flex"><h2>Checks under this configuration</h2>
<div>{" · ".join(f'<span class="{s}">{n} {s}</span>' for s, n in counts.items())}</div></div>
<div class="track">{"".join(map(bar, series))}</div><small>Oldest to newest · Each bar is one check. Hover for details.</small></section>
<section><h2>Latest pairs</h2><p>Shared concentration limit · {percent(r.get("limit_pct"))} {"" if campaign else " / Budget per request · " + escape(r.get("budget_usd", "—")) + " USD"}</p>
<table><tr><th>Models</th><th>Shared</th><th>Policy</th><th>Reasons</th></tr>{pair_rows}</table></section>
<section><h2>Changes across retained checks</h2><table><tr><th>Checked</th><th>Policy</th><th>Event</th><th>Pool or diagnostic</th></tr>{events}</table></section>
<small>Local history · Last 288 checks · {"" if trial else "Refreshes every minute"}</small></main>
{"" if trial else refresh(r)}
</body></html>"""


STYLE = """<style>
*{box-sizing:border-box}body{margin:0;background:#07121a;color:#ecf3f6;font:16px/1.6 system-ui}
main{max-width:1110px;margin:auto;padding:34px 5%}header,.flex{display:flex;gap:16px;align-items:center;flex-wrap:wrap;justify-content:space-between}
header{border-bottom:1px solid #25414b;padding-bottom:20px;font:600 16px monospace}
a,.pass,strong{color:#73e4c7}.blocked{color:#ffac60}.unknown,#late{color:#b9bcff}
section{border:1px solid #25414b;background:#0d1d26;margin:20px 0;border-radius:15px;padding:20px;overflow:auto}
h1,h2,p{margin:5px 0 12px}h1{font-size:clamp(24px,5vw,40px)}h2{font-size:19px}p,small,th{color:#b2c6ce}
table{font-size:14px;border-collapse:collapse;width:100%;text-align:left;min-width:540px}
th,td{border-top:1px solid #25414b;padding:12px 10px 12px 0;overflow-wrap:anywhere}td:first-child{width:36%}
.track{display:flex;gap:min(.1vw,1px);margin:12px 0}i{height:36px;background:currentColor;flex:1;max-width:32px;border-radius:2px}
i:hover{outline:2px solid white}#late{font-weight:700}.meta{font:14px monospace;letter-spacing:1px}
</style>"""


def header(r, trial, router, links, campaign, action, stamp, badge):
    return f"""
<header><strong>◇ TaoShield / v0.6</strong><span>BITTENSOR · SN64</span>{links}</header>
<section><div class="meta">{"SUBNET ROUTER · " if router else ""}{"OFFLINE TRIAL · HISTORICAL EVIDENCE ONLY" if trial else "PUBLIC METADATA · READ ONLY"}</div>
<h1>{"Exposure monitor" if campaign else "Pool monitor"} &nbsp;<span id="verdict">{badge(r["status"])}</span></h1>
<div id="late" hidden>Update overdue. Last recorded decision is shown in the table below.</div>
<p>Last check · {stamp(r["checked_at"])}<br>Evidence · {stamp(r["observed_at"]) if "observed_at" in r else "Unavailable"}</p>
<div>{action}</div>
<small>{"This is a prediction for an explicit Chutes model retry. Router catalog age is unknown. No routes were changed." if router else "A shared identity measures exposure. It cannot establish an outage or physical independence."}</small></section>
"""


def refresh(r):
    return (
        '<script>if(Date.now()>Date.parse("'
        + escape(r["valid_until"])
        + '")){document.getElementById("late").hidden=false;document.getElementById("verdict").textContent="STALE"}setTimeout(()=>location.reload(),60000)</script>'
    )


def comparison_page(s, lines, r):
    complete = s["slots"] == 288
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TaoShield · 72-hour exposure comparison</title>{STYLE}</head><body><main>
<header><strong>◇ TaoShield / v0.6</strong><span>SN64 · 72 HOURS</span><a href="comparison.json">Summary JSON</a></header>
<section><div class="meta" id="verdict">{"COMPLETE" if complete else "IN PROGRESS"} · {s["slots"]} / 288 SLOTS</div>
<p id="late" hidden>Update overdue. Check the local collector.</p>
<h1>Did the repair reduce overlap?</h1>
<p>Last slot · {escape(r["checked_at"][:19].replace("T", " "))} UTC</p>
<div class="flex"><strong>{s["lower"]} lower</strong><span>{s["equal"]} equal</span>
<span class="blocked">{s["higher"]} higher</span><span class="unknown">{s["unknown"]} excluded</span></div></section>
{lines}<p><span class="pass">■ Pass</span> · <span class="blocked">■ Blocked</span> · <span class="unknown">■ Unknown</span> · One bar per 15-minute slot, oldest first.</p>
<small>Totals compare only matched observations. A missing value on either side excludes that slot.
Bars show each pool’s own overlap policy. Public identities cannot establish physical independence or uptime.</small>
</main>{"" if complete else refresh(r)}</body></html>"""
