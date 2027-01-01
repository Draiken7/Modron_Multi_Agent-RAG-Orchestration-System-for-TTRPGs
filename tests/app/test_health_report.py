"""The numbers in the health report (health_report.py)."""
from types import SimpleNamespace

import health_report


def chart(run_id, seconds=5.0, outcome="answered", attempts=1, failed=0, **workers):
    return {"_id": run_id, "seconds": seconds, "outcome": outcome, "answer_attempts": attempts, "ai_calls": 4,
            "failed_calls": failed, "tokens": 4000, "worker_seconds": workers}


CHARTS = [
    chart("a", seconds=4, router=1, gamemaster=2),
    chart("b", seconds=6, router=1, gamemaster=4),
    chart("c", seconds=60, attempts=2, failed=2, router=1, gamemaster=9),
    chart("d", seconds=3, outcome="game_unclear", attempts=0, router=1, summarizer=1.5),
]


def test_summary():
    report = health_report.summarize(CHARTS, votes={"a": 1, "b": 0, "from-another-place": 0})
    assert report == {
        "Questions": 4,
        "Typical time": "5.0 s",                 # One very slow question does not change it much
        "Slowest": "60.0 s",
        "Approved first time": "67% (2 of 3)",   # "d" had no answer to approve
        "Failed AI calls": "12% (2 of 16)",
        "Typical tokens": 4000,
        "Thumbs up": "50% (1 of 2)",
        "Outcome: answered": "75% (3 of 4)",
        "Outcome: game_unclear": "25% (1 of 4)",
    }


def test_nobody_voted_yet():
    assert health_report.summarize(CHARTS, votes={})["Thumbs up"] == "no data yet"


def test_slowest_worker_comes_first():
    assert health_report.worker_times(CHARTS) == {"gamemaster": 4, "summarizer": 1.5, "router": 1}
    assert list(health_report.worker_times(CHARTS))[0] == "gamemaster"


async def test_printed_report(mongo, health_charts, monkeypatch, capsys):
    async def close():
        pass
    monkeypatch.setattr(health_report, "client", SimpleNamespace(close=close))
    await health_report.main("live")
    assert "No live questions found." in capsys.readouterr().out

    health_charts.insert_many([{**one, "app_env": "live", "asked_at": 1} for one in CHARTS])
    await health_report.main("live")
    printed = capsys.readouterr().out
    assert "Approved first time     67% (2 of 3)" in printed
    assert "gamemaster              4.00" in printed
