"""Build a local pilot kit from reviewed sources, with no upstream router files."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/subnet-router"


def build(dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    source = ROOT / "taoshield"
    files = [
        ROOT / n
        for n in (
            "LICENSE",
            "NOTICE.md",
            "README.md",
            "pyproject.toml",
            "actions/subnet-router/action.yml",
            "docs/v07.md",
            "docs/v08.md",
            "docs/v09.md",
            "docs/v010.md",
            "docs/v09-results.csv",
        )
    ]
    files.extend(
        EXAMPLE / f for f in ("policy.json", "models.json", "models-fixed.json")
    )
    for pattern in ("*.py", "study.html", "advisor.html", "week.html", "data/*.json", "static/*"):
        files.extend(f for f in sorted(source.glob(pattern)) if f.is_file())
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as z:
        z.write(
            EXAMPLE / "taoshield-router.yml", ".github/workflows/taoshield-router.yml"
        )
        z.write(ROOT / "docs/v07.md", "START-HERE.md")
        for f in files:
            z.write(f, "vendor/taoshield/" + f.relative_to(ROOT).as_posix())
    return dest


if __name__ == "__main__":
    print(build(ROOT / "output/v10/dist/TaoShield-v0.10.0-Subnet-Router.zip"))
