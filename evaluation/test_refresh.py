"""Offline tests for the new batch. No network or billable jobs."""

from collections import Counter
from decimal import Decimal
import json

import pytest
import refresh as b
import recompare as r
from taoshield.storage import load


@pytest.mark.parametrize("models", [b.FULL, b.CORE])
def test_paired(models):
    jobs = b.schedule(models)["jobs"]
    assert Counter(j["model"] for j in jobs) == {n: 30 for n in models}
    assert len({(j["id"], j["model"]) for j in jobs}) == 30 * len(models)
    assert all(set(j) == {"id", "text", "model"} for j in jobs)
    assert b.schedule(models)["jobs"] == jobs


@pytest.fixture
def sample(tmp_path, monkeypatch):
    cat = load().catalog
    names = b.CORE[:2]
    monkeypatch.setattr(b, "OUT", tmp_path)
    monkeypatch.setattr(b.time, "sleep", lambda _: None)
    models = {
        n: dict(
            version="v1",
            chute_id=str(cat.models[n].chute_id),
            rates=cat.models[n].pricing.model_dump(mode="json"),
        )
        for n in [b.PRIMARY, *names]
    }

    def scan(_):
        return dict(
            at=b.run90.now(), models=models, catalog=cat.model_dump(mode="json")
        )

    monkeypatch.setattr(b, "scan", scan)
    answers = r.read(b.ROOT / "answers.json")

    def invoke(session, key, job, spec, rates):
        return dict(
            id=job["id"],
            model=job["model"],
            started_at=b.run90.now(),
            elapsed_ms=100,
            http=200,
            status="ok",
            complete=True,
            finish="stop",
            rates=rates,
            prompt_tokens=400,
            completion_tokens=38,
            text=json.dumps(answers[job["id"]]),
            reserved_usd=str(b.run90.reserve(rates)),
        )

    monkeypatch.setattr(b.run90, "invoke", invoke)
    return tmp_path, names


def test_single_use_and_version_guard(sample):
    dest, names = sample
    with pytest.raises(ValueError, match="budget"):
        b.execute("dummy_token", names, Decimal(0))
    b.execute("dummy_token", names, Decimal(".35"))
    with pytest.raises(ValueError, match="already started"):
        b.execute("dummy_token", names, Decimal(".35"))
    assert not any(
        b"dummy_token" in f.read_bytes()
        for f in dest.iterdir()
        if f.suffix in (".json", ".jsonl")
    )
    _, scores, table = r.rescore(dest)
    assert len(scores) == 2 and all(t["passed"] == 30 for t in table)
    post = r.read(dest / "postflight.json")
    post["models"][names[0]]["version"] = "v2"
    b.run90.save(dest / "postflight.json", post)
    assert list(r.rescore(dest)[1]) == [names[1]]
    records = b.rows(dest / "results.jsonl")
    records[1].pop("completion_tokens")
    (dest / "results.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in records), encoding="utf8"
    )
    assert sum(q["missing_usage"] for q in r.rescore(dest)[2]) == 1
    (dest / "results.jsonl").write_text("", encoding="utf8")
    with pytest.raises(ValueError, match="Incomplete"):
        r.rescore(dest)


def test_denied_does_not_retry(sample, monkeypatch):
    dest, names = sample
    monkeypatch.setattr(
        b.run90,
        "invoke",
        lambda *_: dict(http=401, status="error", elapsed_ms=12, reserved_usd="0.0001"),
    )
    with pytest.raises(ValueError, match="no retries"):
        b.execute("dummy_token", names, Decimal(".35"))
    assert len(b.rows(dest / "results.jsonl")) == 1
    assert not (dest / "completed.json").exists()


def test_advisor_local_refresh_checks_prompts_and_prices(sample):
    dest, names = sample
    b.execute("dummy_token", names, Decimal(".35"))
    plan = r.read(dest / "plan.json")
    plan["jobs"][0]["text"] = "different"
    b.run90.save(dest / "plan.json", plan)
    with pytest.raises(ValueError, match="ticket suite"):
        r.tickets.rescore(dest)
    plan.update(b.schedule(names))
    b.run90.save(dest / "plan.json", plan)
    check = r.read(dest / "postflight.json")
    check["models"][names[0]]["rates"]["prompt"] = "0"
    b.run90.save(dest / "postflight.json", check)
    with pytest.raises(ValueError, match="Catalog mismatch"):
        r.tickets.rescore(dest)


@pytest.mark.parametrize("subset", [False, True])
def test_forward_boundary(sample, monkeypatch, subset):
    dest, names = sample
    b.execute("dummy_token", names, Decimal(".35"))
    post, scores, table = r.rescore(dest)
    now = r.stamp(post["at"])
    start = int(now) - 100 * 900 - 60
    order = [b.PRIMARY, *names]
    if subset:
        # The full campaign contains additional models and uses its own order.
        order = [names[1], "absent/from-test", b.PRIMARY, names[0]]
    monkeypatch.setattr(r.study, "read_plan", lambda _: (start, order))

    def analyze(folder, epoch, models, at, on_sample):
        data = []
        times = []
        for i in range(103):
            stamp = r.study.iso(epoch + i * 900)
            sample = dict(
                finished=stamp,
                catalog={n: dict(id=m["chute_id"]) for n, m in post["models"].items()},
                observations={n: dict(started_at=stamp, version="v1") for n in models},
            )
            on_sample(i, sample)
            if subset:
                data.append(
                    [None, 90, 0, None, None, 0]
                    if i < 101
                    else [None, 0, 0, None, None, 80]
                )
            else:
                data.append([0, 90, 0] if i < 101 else [80, 0, 0])
            times.append(stamp)
        return (
            dict(
                as_of=r.study.iso(at), end=r.study.iso(epoch + 288 * 900), final=False
            ),
            times,
            data,
        )

    monkeypatch.setattr(r.study, "analyze", analyze)
    report = r.evaluate(dest, dest, now + 2000)
    assert report["first_forward"] == 101
    assert report["replay"]["experiment"]["matched"] == 5
    forward = report["forward"]["experiment"]
    assert forward["matched"] == forward["stable"] == 2
    assert [row["slot"] for row in forward["observations"]] == [101, 102]
    assert forward["results"][-1]["shared_pct"] == 100
    assert report["replay"]["experiment"]["results"][-1]["shared_pct"] == 0
    r.publish(dest / "comparison", report)
    assert "dummy_token" not in (dest / "comparison/index.html").read_text(
        encoding="utf8"
    )
