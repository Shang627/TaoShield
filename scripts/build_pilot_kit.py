"""Create a local advisory pilot kit. Include no campaign or private test files."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "output/v10/dist"
WHEEL = "taoshield-0.10.0.dev0-py3-none-any.whl"


def build():
    wheel = DIST / WHEEL
    with ZipFile(wheel) as package:
        if package.testzip() or "taoshield/week.html" not in package.namelist():
            raise ValueError("Incomplete wheel")
    guide = (ROOT / "docs/v010.md").read_text("utf8").split("## Seven-day")[0]
    guide = guide.replace(
        "Use a trusted checkout of this branch with Python 3.11 or later. Install it once with `python -m pip install -e .`.",
        f"Use Python 3.11 or later in a fresh virtual environment. Install with `python -m pip install ./{WHEEL}`. Dependency installation may need internet access.",
    )
    files = {WHEEL: wheel.read_bytes(), "START-HERE.md": guide.encode()}
    for name in (
        "LICENSE",
        "NOTICE.md",
        "examples/pr1/pool.json",
        "examples/pr1/before.json",
    ):
        files[name] = (ROOT / name).read_bytes()
    dest = DIST / "TaoShield-v0.10-dev-pilot.zip"
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
        archive.writestr(
            "SHA256SUMS",
            "".join(
                f"{sha256(data).hexdigest()}  {name}\n" for name, data in files.items()
            ),
        )
    return dest


if __name__ == "__main__":
    print(build())
