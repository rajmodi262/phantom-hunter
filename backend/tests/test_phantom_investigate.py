"""Investigator agent loop: plan a search, read, re-score, decide whether to stop. No network, no model: search is scripted."""

import asyncio

import pytest

import app.database as D
from app.phantom import investigate as INV
from app.phantom import pipeline as P
from app.phantom.models import PhArticle, PhMention, PhProject, PhRun
from tests.conftest import TestSessionLocal

WEAK_POWER = "No verified evidence that power is secured (PPA, grid connection or substation)"


@pytest.fixture
def project(monkeypatch):
    monkeypatch.setattr(D, "SessionLocal", TestSessionLocal)
    s = TestSessionLocal()
    p = PhProject(name="YTL Kulai campus", developer="YTL", city="Kulai", country="Malaysia",
                  reality_score=0.40, stage=1, weakest_assumption=WEAK_POWER, n_sources=1)
    a = PhArticle(url="https://example.com/a", title="YTL plans Kulai campus")
    s.add_all([p, a])
    s.flush()
    s.add(PhMention(article_id=a.id, project_id=p.id, data={"name": "YTL Kulai campus"}))
    s.commit()
    pid = str(p.id)
    s.close()
    return pid


def _script(monkeypatch, *steps):
    """Each step is the search result for one query: (new_articles, mentions) or an Exception to raise."""
    queries, left = [], list(steps)

    async def fake(query, region):
        queries.append((query, region))
        nxt = left.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        new, mentions = nxt
        return {"results": 5, "relevant": 3, "new_articles": new, "read": new, "mentions": mentions}
    monkeypatch.setattr(INV, "_search_and_read", fake)
    return queries


def _rebuild_sets(monkeypatch, score=None, weakest=None):
    calls = []

    def rebuild():
        calls.append(1)
        s = TestSessionLocal()
        p = s.query(PhProject).first()
        if score is not None:
            p.reality_score = score
        if weakest is not None:
            p.weakest_assumption = weakest
        s.commit()
        s.close()
    monkeypatch.setattr(P, "rebuild_projects", rebuild)
    return calls


def test_stops_as_soon_as_new_evidence_moves_the_score(project, monkeypatch):
    queries = _script(monkeypatch, (0, 0), (2, 3))
    rebuilt = _rebuild_sets(monkeypatch, score=0.70)
    steps = []

    async def emit(s):
        steps.append(s)
    out = asyncio.run(INV.investigate(project, emit))
    assert out["stop"] == "found" and out["steps"] == 2 and rebuilt == [1]          # rebuilt only when mentions arrived
    assert out["before"]["score"] == 0.40 and out["after"]["score"] == 0.70
    assert queries[0] == ("YTL Kulai data centre power supply agreement", "malaysia")
    assert "Kulai" not in queries[1][0]                                              # first search found nothing: widened
    assert steps == out["trace"] and steps[0]["step"] == 0 and steps[-1]["thought"] == "Score moved +30 points."


def test_a_changed_weakest_assumption_also_counts_as_progress(project, monkeypatch):
    _script(monkeypatch, (1, 1))
    _rebuild_sets(monkeypatch, weakest="No verified evidence that construction has started")
    out = asyncio.run(INV.investigate(project))
    assert out["stop"] == "found" and out["after"]["weakest"].endswith("construction has started")


def test_runs_out_of_budget_when_nothing_is_found_and_survives_a_failed_search(project, monkeypatch):
    _script(monkeypatch, RuntimeError("feed down"), (0, 0), (1, 2), (0, 0))
    _rebuild_sets(monkeypatch)                                                       # mentions arrive but the score stays
    out = asyncio.run(INV.investigate(project))
    assert out["stop"] == "budget" and out["steps"] == INV.MAX_STEPS
    thoughts = [t["thought"] for t in out["trace"]]
    assert "The search failed; trying the next angle." in thoughts
    assert "New mentions, but the score did not move." in thoughts
    assert out["after"]["score"] == out["before"]["score"]


def test_stops_when_every_query_has_been_tried(project, monkeypatch):
    _script(monkeypatch, *[(1, 0)] * 10)
    out = asyncio.run(INV.investigate(project, max_steps=10))
    assert out["stop"] == "exhausted" and out["steps"] == 4 and out["trace"][-1]["action"] == "stop"


def test_unknown_project_is_refused(monkeypatch):
    monkeypatch.setattr(D, "SessionLocal", TestSessionLocal)
    with pytest.raises(ValueError):
        asyncio.run(INV.investigate("00000000-0000-0000-0000-000000000000"))


def test_background_run_stores_the_result_or_the_failure(project, monkeypatch):
    from app.services import websocket_manager as W
    sent = []

    async def broadcast(channel, msg):
        sent.append(msg["type"])
    monkeypatch.setattr(W.ws_manager, "broadcast", broadcast)
    _script(monkeypatch, (1, 1))
    _rebuild_sets(monkeypatch, score=0.9)
    s = TestSessionLocal()
    ok, bad = PhRun(region="investigate:x"), PhRun(region="investigate:y")
    s.add_all([ok, bad])
    s.commit()
    ok_id, bad_id = str(ok.id), str(bad.id)
    s.close()
    asyncio.run(INV.run(ok_id, project))
    asyncio.run(INV.run(bad_id, "00000000-0000-0000-0000-000000000000"))
    s = TestSessionLocal()
    r_ok = s.query(PhRun).filter(PhRun.id == ok_id).first()
    r_bad = s.query(PhRun).filter(PhRun.id == bad_id).first()
    assert r_ok.status == "completed" and r_ok.stats["stop"] == "found" and len(r_ok.log) == 3 and r_ok.finished_at
    assert r_bad.status == "failed" and "not found" in r_bad.stats["error"]
    assert sent.count("hunt_finished") == 2 and "investigator_step" in sent
    s.close()
