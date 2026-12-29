import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .models import Bundle

SAMPLE = Path(__file__).parent / "data/sample.json"
TRIAL = Path(__file__).parent / "data/trial.json"


def load(path=SAMPLE):
    return Bundle.model_validate_json(Path(path).read_bytes())


def atomic_write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf8", dir=path.parent, delete=False) as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def compare(old, new):
    if old is None or old == new:
        return {}
    return {
        key: dict(saved=old.get(key), computed=new.get(key))
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
    }
