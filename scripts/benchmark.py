"""Measure the real JSON path, from file read through all frames to serialization."""

from pathlib import Path
import json
import platform
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from taoshield.storage import load
from taoshield.service import prepare

times = []
for _ in range(20):
    start = time.perf_counter()
    b, series, _, _ = prepare(load())
    b.model_dump_json()
    times.append(round((time.perf_counter() - start) * 1000, 2))
print(
    json.dumps(
        dict(
            python=platform.python_version(),
            machine=platform.machine(),
            cpu=platform.processor(),
            os=platform.system(),
            models=len(b.catalog.models),
            planned=len(b.frames),
            p95_ms=sorted(times)[18],
            times_ms=times,
        ),
        indent=2,
    )
)
