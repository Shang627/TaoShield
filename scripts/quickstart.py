"""Repeat the real PR #1 decisions and verify the suggested change offline."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

EVIDENCE = Path(__file__).resolve().parents[1] / "examples" / "pr1"


def check(label, expected, *args):
    run = subprocess.run(
        [sys.executable, "-I", "-m", "taoshield", *args],
        capture_output=True,
        encoding="utf-8",
    )
    if not run.stdout.strip():
        raise SystemExit(run.stderr or "Install the project with python -m pip install .")
    result = json.loads(run.stdout)
    if run.returncode != expected or result.get("differences") or "analysis" not in result:
        raise SystemExit(f"{label} failed to reproduce. {result.get('error', run.returncode)}")
    analysis = result["analysis"]
    share = analysis["pool"]["pairs"][0]["concentration"]["pct"]
    print(f"{label:<27} {['PASS', 'BLOCK'][expected]:<5}  {share:3.0f}% shared")
    return share, result["model"]


def main():
    before = EVIDENCE / "before.json"
    with TemporaryDirectory() as work:
        config = Path(work) / "suggested.json"
        first, _ = check("PR #1 original", 1, "check", "--snapshot", before, "--suggest", config)
        if not config.exists():
            raise SystemExit("The original check did not produce a repair.")
        same, pool = check("Repair on same snapshot", 0, "check", "--snapshot", before, "--config", config)
        final, approved = check("PR #1 follow-up", 0, "replay", EVIDENCE / "after.json")
        if (first, same, final) != (90, 0, 0) or pool != approved:
            raise SystemExit("Unexpected evidence or a different suggested pool.")
    print(f"Verified offline. Repaired model string\n{pool}")


if __name__ == "__main__":
    main()
