"""Digest, alerts, trends, review of digest items, source manager and pipeline runs API."""

import fakeredis
from sqlalchemy import select

from app.api.v1 import pipeline as pipeline_api
from app.api.v1 import sources as sources_api
from app.core.db import SessionLocal
from app.main import app
from app.models import NewsItem, PipelineRun, ReviewTask, Source
from app.models.enums import NewsStatus, ReviewReason, Role, RunKind, RunStatus
from app.pipeline.fixtures import RecordingTransport
from tests.conftest import login, make_user


def _task(drug: str, reason: ReviewReason | None = None) -> str:
    with SessionLocal() as db:
        stmt = (
            select(ReviewTask.id)
            .join(NewsItem, NewsItem.id == ReviewTask.entity_id)
            .where(NewsItem.drug_name == drug)
        )
        if reason:
            stmt = stmt.where(ReviewTask.reason == reason)
        return str(db.scalar(stmt))


def test_public_digest_shows_published_items_in_plain_language(run_daily, client):
    run_daily()
    r = client.get("/api/v1/digest")
    assert r.status_code == 200
    d = r.json()
    assert d["mode"] == "public" and d["timezone"] == "Asia/Phnom_Penh"
    assert d["disclaimer"] and d["count"] == 2
    recalls = next(s for s in d["sections"] if s["event_type"] == "recall")["items"]
    assert {i["drug_name"] for i in recalls} == {"metformin", "amlodipine"}
    assert "Ask your pharmacist" in recalls[0]["summary"]
    assert "confidence" not in recalls[0]  # professional-only field
    assert [i["drug_name"] for i in d["urgent"]] == ["amlodipine"]
    assert d["sponsored"] == []


def test_professional_digest_and_khmer_fallback(run_daily, client):
    run_daily()
    make_user("pro@example.com", Role.professional)
    h = login(client, "pro@example.com")
    d = client.get("/api/v1/digest?lang=km&mode=professional", headers=h).json()
    item = d["sections"][0]["items"][0]
    assert d["mode"] == "professional" and item["confidence"] == "high"
    assert item["headline"]  # fake LLM leaves Khmer empty -> English fallback


def test_alerts_and_trends(run_daily, client):
    run_daily()
    alerts = client.get("/api/v1/alerts/active").json()
    assert [a["drug_name"] for a in alerts["items"]] == ["amlodipine"]
    assert alerts["emergency_number"] == "119"
    t = client.get("/api/v1/trends/latest").json()
    assert t["narrative"] and "metrics" not in t


def test_held_items_are_hidden_until_a_pharmacist_approves(run_daily, client):
    run_daily()
    make_user("rx@example.com", Role.pharmacist_reviewer)
    h = login(client, "rx@example.com")
    with SessionLocal() as db:
        cipro = db.scalar(select(NewsItem).where(NewsItem.drug_name == "ciprofloxacin"))
    assert client.get(f"/api/v1/digest/items/{cipro.id}").status_code == 404
    assert client.get(f"/api/v1/digest/items/{cipro.id}", headers=h).json()["status"] == (
        "in_review"
    )

    tasks = client.get("/api/v1/review/tasks?entity_type=news_item", headers=h).json()
    assert {t["reason"] for t in tasks} == {
        "clinical_change",
        "low_confidence",
        "sponsored",
        "post_publish",
    }
    task_id = _task("ciprofloxacin")
    detail = client.get(f"/api/v1/review/tasks/{task_id}", headers=h).json()
    assert detail["current"]["event_type"] == "safety_warning" and detail["verifier_notes"]

    r = client.post(
        f"/api/v1/review/tasks/{task_id}/approve",
        headers=h,
        json={"note": "Checked against label", "edits": {"headline": {"km": "ការព្រមាន"}}},
    )
    assert r.json() == {"status": "edited", "item_status": "published"}
    item = client.get(f"/api/v1/digest/items/{cipro.id}?lang=km").json()
    assert item["headline"] == "ការព្រមាន"
    assert (
        client.post(f"/api/v1/review/tasks/{task_id}/approve", headers=h, json={}).status_code
        == 409
    )


def test_sponsored_item_is_labelled_and_separated(run_daily, client):
    run_daily()
    make_user("rx@example.com", Role.pharmacist_reviewer)
    h = login(client, "rx@example.com")
    client.post(f"/api/v1/review/tasks/{_task('atorvastatin')}/approve", headers=h, json={})
    d = client.get("/api/v1/digest").json()
    assert [i["drug_name"] for i in d["sponsored"]] == ["atorvastatin"]
    assert d["sponsored"][0]["label"] == "Sponsored"
    assert all(i["drug_name"] != "atorvastatin" for s in d["sections"] for i in s["items"])


def test_rejecting_a_post_publish_check_retracts_the_alert(run_daily, client):
    run_daily()
    make_user("rx@example.com", Role.pharmacist_reviewer)
    h = login(client, "rx@example.com")
    task_id = _task("amlodipine", ReviewReason.post_publish)
    assert (
        client.post(f"/api/v1/review/tasks/{task_id}/reject", headers=h, json={}).status_code == 422
    )  # a reason is required
    r = client.post(
        f"/api/v1/review/tasks/{task_id}/reject", headers=h, json={"note": "Wrong product"}
    )
    assert r.json()["item_status"] == "rejected"
    assert client.get("/api/v1/alerts/active").json()["items"] == []


def test_source_manager_is_admin_only_and_new_sources_start_unapproved(catalogue, client):
    make_user("admin@example.com", Role.admin)
    make_user("rx@example.com", Role.pharmacist_reviewer)
    admin, rx = login(client, "admin@example.com"), login(client, "rx@example.com")
    assert client.get("/api/v1/sources", headers=rx).status_code == 403
    body = {
        "name": "Sample pharmacy trade news 2",
        "kind": "shortage_list",
        "method": "rss",
        "url": "https://news.example.org/pharmacy/feed.xml",
        "trust": "secondary",
    }
    r = client.post("/api/v1/sources", headers=admin, json=body)
    assert r.status_code == 201 and r.json()["approved"] is False
    assert client.post("/api/v1/sources", headers=admin, json=body).status_code == 409
    sid = r.json()["id"]
    r = client.patch(
        f"/api/v1/sources/{sid}", headers=admin, json={"enabled": True, "robots_checked": True}
    )
    assert r.json()["approved"] is True

    t = RecordingTransport()
    from app.pipeline.fetchers import make_http_client

    app.dependency_overrides[sources_api.get_http] = lambda: make_http_client(t())
    try:
        preview = client.post(f"/api/v1/sources/{sid}/test", headers=admin).json()
        assert preview["robots_allowed"] and preview["count"] == 2
        with SessionLocal() as db:
            ddf = db.scalar(select(Source).where(Source.name == "Cambodia DDF announcements"))
        blocked = client.post(f"/api/v1/sources/{ddf.id}/test", headers=admin).json()
        assert blocked["robots_allowed"] is False
    finally:
        app.dependency_overrides.clear()


def test_pipeline_runs_api(run_daily, client):
    make_user("admin@example.com", Role.admin)
    make_user("pro@example.com", Role.professional)
    admin = login(client, "admin@example.com")
    assert (
        client.post(
            "/api/v1/pipeline/runs", headers=login(client, "pro@example.com"), json={}
        ).status_code
        == 403
    )

    def executor(kind, run_id, user):
        from app.agents.fake import FakeLLM
        from app.pipeline.fetchers import make_http_client
        from app.pipeline.fixtures import fixture_transport
        from app.pipeline.runner import run_pipeline

        with make_http_client(fixture_transport()) as http:
            run_pipeline(kind, run_id=run_id, llm=FakeLLM(), http=http, triggered_by=user)

    app.dependency_overrides[pipeline_api.get_executor] = lambda: executor
    try:
        r = client.post("/api/v1/pipeline/runs", headers=admin, json={"kind": "recall_fast"})
        assert r.status_code == 202
        run_id = r.json()["id"]
        detail = client.get(f"/api/v1/pipeline/runs/{run_id}", headers=admin).json()
        assert detail["status"] == "succeeded"
        actions = [e["action"] for e in detail["audit"]]
        assert actions[0] == "pipeline.start" and actions[-1] == "pipeline.finish"
        assert "agent.extract" in actions and "publisher.publish" in actions
        assert client.get("/api/v1/pipeline/runs", headers=admin).json()[0]["id"] == run_id
    finally:
        app.dependency_overrides.clear()

    with SessionLocal() as db:  # a run already in progress blocks a second one
        db.add(PipelineRun(kind=RunKind.daily, status=RunStatus.running))
        db.commit()
    assert (
        client.post("/api/v1/pipeline/runs", headers=admin, json={"kind": "daily"}).status_code
        == 409
    )


def test_worker_lock_prevents_overlapping_runs(monkeypatch):
    from app import worker

    r = fakeredis.FakeRedis()
    calls = []
    monkeypatch.setattr(worker, "run_pipeline", lambda kind, **kw: calls.append(kind))
    with worker.run_lock(r, RunKind.daily) as got:
        assert got
        assert worker.locked_run(RunKind.daily, r) is False  # held elsewhere
    assert worker.locked_run(RunKind.daily, r) is True
    assert calls == [RunKind.daily]


def test_scheduler_jobs():
    from app import worker

    jobs = {j.id: j for j in worker.build_scheduler().get_jobs()}
    assert str(jobs["daily"].trigger.timezone) == "Asia/Phnom_Penh"
    assert "hour='6'" in str(jobs["daily"].trigger)
    assert jobs["recall_fast"].trigger.interval.total_seconds() == 600


def test_news_status_enum_values_unchanged():
    assert {s.value for s in NewsStatus} == {"new", "in_review", "published", "rejected"}
