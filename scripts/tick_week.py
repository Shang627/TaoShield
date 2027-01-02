"""Worker run by Task Scheduler. Uses the isolated runtime beside the frozen plan."""

from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import watch72  # noqa: E402
from taoshield import live, week  # noqa: E402

if __name__ == "__main__":
    folder = ROOT.parent if ROOT.name == "runtime" else ROOT / "output/v10"
    with live.exclusive(folder / "tick.lock"):
        if sys.argv[1:] == ["tick"]:
            status = week.tick(folder, watch72.capture, time.time)
        elif sys.argv[1:] == ["report"]:
            status = week.report(folder, time.time())
        else:
            raise SystemExit("Expected tick or report")
        if sys.stdout:
            print(status["as_of"], status["recorded"], status["errors"], status["next"])
