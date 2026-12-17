"""Subscriptions, matching, fan-out, delivery (push, email, in-app), retries, 15-minute target."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AppUser, DeviceToken, NewsItem, Notification, ReviewTask
from app.models.enums import (
    Channel,
    NotificationStatus,
    ReviewReason,
    Role,
)
from app.notify.delivery import alert_latency_minutes, deliver_pending
from app.notify.matching import queue_for_item
from app.notify.senders import (
    ExpoPushSender,
    InvalidRecipient,
    LogEmailSender,
    LogPushSender,
    PushMessage,
    SendError,
)
from tests.conftest import login, make_user

TOKEN = "ExponentPushToken[sample-device-0001]"


def subscribe(client, h, target, value, channels=("in_app",), urgent_only=False):
    r = client.post(
        "/api/v1/me/subscriptions",
        headers=h,
        json={
            "target": target,
            "target_value": value,
            "channels": list(channels),
            "urgent_only": urgent_only,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def notes_for(email: str) -> list[Notification]:
    with SessionLocal() as db:
        uid = db.scalar(select(AppUser.id).where(AppUser.email == email))
        return list(db.scalars(select(Notification).where(Notification.user_id == uid)))


def _drug(db, n: Notification) -> str:
    return db.get(NewsItem, n.news_item_id).drug_name


# ------------------------------------------------------------------ subscriptions API
def test_subscriptions_are_validated_and_private(catalogue, client):
    make_user("a@example.com", Role.professional)
    make_user("b@example.com", Role.public)
    a, b = login(client, "a@example.com"), login(client, "b@example.com")
    assert client.get("/api/v1/me/subscriptions").status_code == 401

    s = subscribe(client, a, "atc_group", "c08")
    assert s["target_value"] == "C08" and s["label"]
    assert subscribe(client, a, "brand", "norvasc")["target_value"] == "Norvasc"
    assert subscribe(client, a, "disease", "5a11")["target_value"] == "5A11"
    assert subscribe(client, a, "manufacturer", "pfizer")["target_value"] == "Pfizer"

    bad = client.post(
        "/api/v1/me/subscriptions",
        headers=a,
        json={"target": "atc_group", "target_value": "Q99"},
    )
    assert bad.status_code == 422
    again = client.post(
        "/api/v1/me/subscriptions",
        headers=a,
        json={"target": "atc_group", "target_value": "C08"},
    )
    assert again.status_code == 409
    no_channel = client.post(
        "/api/v1/me/subscriptions",
        headers=a,
        json={"target": "atc_group", "target_value": "A10", "channels": []},
    )
    assert no_channel.status_code == 422

    assert (
        client.patch(
            f"/api/v1/me/subscriptions/{s['id']}", headers=b, json={"urgent_only": True}
        ).status_code
        == 404
    )
    r = client.patch(
        f"/api/v1/me/subscriptions/{s['id']}",
        headers=a,
        json={"urgent_only": True, "channels": ["email"]},
    )
    assert r.json()["urgent_only"] is True and r.json()["channels"] == ["email"]
    assert client.delete(f"/api/v1/me/subscriptions/{s['id']}", headers=b).status_code == 404
    assert client.delete(f"/api/v1/me/subscriptions/{s['id']}", headers=a).status_code == 204
    assert len(client.get("/api/v1/me/subscriptions", headers=a).json()) == 3
    assert client.get("/api/v1/me/subscriptions", headers=b).json() == []


def test_device_tokens_move_between_accounts(catalogue, client):
    make_user("a@example.com", Role.public)
    make_user("b@example.com", Role.public)
    a, b = login(client, "a@example.com"), login(client, "b@example.com")
    assert (
        client.post(
            "/api/v1/me/devices", headers=a, json={"token": TOKEN, "platform": "android"}
        ).status_code
        == 201
    )
    client.post("/api/v1/me/devices", headers=b, json={"token": TOKEN, "platform": "ios"})
    with SessionLocal() as db:
        d = db.scalar(select(DeviceToken))
        assert db.get(AppUser, d.user_id).email == "b@example.com"
    assert (
        client.delete("/api/v1/me/devices", headers=a, params={"token": TOKEN}).status_code == 204
    )
    with SessionLocal() as db:
        assert db.scalar(select(DeviceToken)) is not None  # not a's to delete
    client.delete("/api/v1/me/devices", headers=b, params={"token": TOKEN})
    with SessionLocal() as db:
        assert db.scalar(select(DeviceToken)) is None


# ------------------------------------------------------------------ matching and delivery
@pytest.fixture
def subscribers(catalogue, client):
    """A: cardiovascular group on every channel, with a phone. B: Norvasc brand, urgent only.
    C: diabetes medicines, urgent only. D: type 2 diabetes. E: inactive account."""
    for email, role in [
        ("a@example.com", Role.professional),
        ("b@example.com", Role.public),
        ("c@example.com", Role.public),
        ("d@example.com", Role.public),
        ("e@example.com", Role.public),
    ]:
        make_user(email, role)
    h = {e: login(client, f"{e}@example.com") for e in "abcde"}
    subscribe(client, h["a"], "atc_group", "C", ("push", "email", "in_app"))
    client.post("/api/v1/me/devices", headers=h["a"], json={"token": TOKEN, "platform": "android"})
    subscribe(client, h["b"], "brand", "Norvasc", urgent_only=True)
    subscribe(client, h["c"], "atc_group", "A10", urgent_only=True)
    subscribe(client, h["d"], "disease", "5A11")
    subscribe(client, h["e"], "atc_group", "C")
    with SessionLocal() as db:
        db.scalar(select(AppUser).where(AppUser.email == "e@example.com")).is_active = False
        db.commit()
    return h


def test_published_items_reach_matching_subscribers(subscribers, run_daily, client):
    push, email = LogPushSender(), LogEmailSender()
    run = run_daily(push=push, email=email)
    assert run.stats["notifications_queued"] == 5
    assert run.stats["delivery_sent_push"] == 1 and run.stats["delivery_sent_email"] == 1

    with SessionLocal() as db:
        a = notes_for("a@example.com")
        assert {(_drug(db, n), n.channel) for n in a} == {
            ("amlodipine", Channel.push),
            ("amlodipine", Channel.email),
            ("amlodipine", Channel.in_app),
        }
        assert all(n.status == NotificationStatus.sent and n.is_urgent for n in a)
        # Generic amlodipine recall reaches the Norvasc brand subscriber
        assert [_drug(db, n) for n in notes_for("b@example.com")] == ["amlodipine"]
        assert notes_for("c@example.com") == []  # metformin recall is not urgent
        assert [_drug(db, n) for n in notes_for("d@example.com")] == ["metformin"]
        assert notes_for("e@example.com") == []  # inactive

        # 15-minute target, measured from first fetching the source document.
        for n in a:
            assert alert_latency_minutes(db, n) < 15

    assert push.sent[0].title.startswith("Urgent: ") and push.sent[0].urgent
    assert push.sent[0].data["event_type"] == "recall"
    mail = email.sent[0]
    assert mail.to == "a@example.com" and "Information only" in mail.text
    assert "fda.gov" in mail.text and "/settings/alerts" in mail.text

    feed = client.get("/api/v1/me/notifications", headers=subscribers["d"]).json()
    assert feed["unread"] == 1 and feed["items"][0]["item"]["drug_name"] == "metformin"
    assert "Ask your pharmacist" in feed["items"][0]["item"]["summary"]  # public wording
    nid = feed["items"][0]["id"]
    assert (
        client.post(f"/api/v1/me/notifications/{nid}/read", headers=subscribers["a"]).status_code
        == 404
    )
    client.post(f"/api/v1/me/notifications/{nid}/read", headers=subscribers["d"])
    assert client.get("/api/v1/me/notifications?unread=true", headers=subscribers["d"]).json() == {
        "unread": 0,
        "items": [],
    }


def test_fan_out_is_idempotent(subscribers, run_daily):
    run_daily(deliver=False)
    with SessionLocal() as db:
        before = len(list(db.scalars(select(Notification))))
        for n in db.scalars(select(NewsItem)):
            assert queue_for_item(db, n) == 0
        db.commit()
        assert len(list(db.scalars(select(Notification)))) == before


def test_approving_a_held_item_notifies_subscribers(subscribers, run_daily, client):
    subscribe(client, subscribers["d"], "atc_group", "J01")
    run_daily(deliver=False)
    assert all(_n.channel == Channel.in_app for _n in notes_for("d@example.com"))
    make_user("rx@example.com", Role.pharmacist_reviewer)
    rx = login(client, "rx@example.com")
    with SessionLocal() as db:
        task = db.scalar(
            select(ReviewTask)
            .join(NewsItem, NewsItem.id == ReviewTask.entity_id)
            .where(NewsItem.drug_name == "ciprofloxacin")
        )
    client.post(f"/api/v1/review/tasks/{task.id}/approve", headers=rx, json={})
    with SessionLocal() as db:
        assert "ciprofloxacin" in {_drug(db, n) for n in notes_for("d@example.com")}


def test_retracting_an_alert_stops_unsent_notifications(subscribers, run_daily, client):
    run_daily(deliver=False)
    make_user("rx@example.com", Role.pharmacist_reviewer)
    rx = login(client, "rx@example.com")
    with SessionLocal() as db:
        task = db.scalar(select(ReviewTask).where(ReviewTask.reason == ReviewReason.post_publish))
    client.post(
        f"/api/v1/review/tasks/{task.id}/reject", headers=rx, json={"note": "Wrong product"}
    )
    with SessionLocal() as db:
        stats = deliver_pending(db, LogPushSender(), LogEmailSender())
    assert stats.get("sent_push", 0) == 0
    for n in notes_for("a@example.com"):
        assert n.status == NotificationStatus.failed and n.last_error == "retracted by reviewer"


class FailingEmail:
    def __init__(self):
        self.calls = 0

    def send(self, message):
        self.calls += 1
        raise SendError("SMTP server unavailable")


def test_failed_sends_retry_with_backoff_then_give_up(subscribers, run_daily, monkeypatch):
    run_daily(deliver=False)
    mail = FailingEmail()
    with SessionLocal() as db:
        stats = deliver_pending(db, LogPushSender(), mail)
    assert stats["retry_later"] == 1 and stats["sent_push"] == 1
    with SessionLocal() as db:
        assert deliver_pending(db, LogPushSender(), mail).get("retry_later", 0) == 0  # not due
    for _ in range(10):  # make it due again until attempts run out
        with SessionLocal() as db:
            for n in db.scalars(
                select(Notification).where(Notification.status == NotificationStatus.queued)
            ):
                n.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
            db.commit()
            deliver_pending(db, LogPushSender(), mail)
    email_note = next(n for n in notes_for("a@example.com") if n.channel == Channel.email)
    assert email_note.status == NotificationStatus.failed and email_note.attempts == 5
    assert mail.calls == 5 and "SMTP" in email_note.last_error


def test_push_without_devices_fails_without_retry(subscribers, run_daily):
    with SessionLocal() as db:
        for d in db.scalars(select(DeviceToken)):
            db.delete(d)
        db.commit()
    run_daily(push=LogPushSender(), email=LogEmailSender())
    push = next(n for n in notes_for("a@example.com") if n.channel == Channel.push)
    assert push.status == NotificationStatus.failed and push.attempts == 1


# ------------------------------------------------------------------ Expo sender
def _expo(handler):
    return ExpoPushSender(http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_expo_sender_payload_and_ticket_handling():
    seen = {}

    def handler(request):
        import json

        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"status": "ok", "id": "t1"},
                    {
                        "status": "error",
                        "message": "gone",
                        "details": {"error": "DeviceNotRegistered"},
                    },
                    {
                        "status": "error",
                        "message": "rate limited",
                        "details": {"error": "MessageRateExceeded"},
                    },
                ]
            },
        )

    msgs = [
        PushMessage(f"ExponentPushToken[{i}]", "Urgent: Recall", "body", {"x": 1}, True)
        for i in range(3)
    ]
    res = _expo(handler).send(msgs)
    assert res[0] is None and isinstance(res[1], InvalidRecipient)
    assert isinstance(res[2], SendError)
    first = seen["body"][0]
    assert first["priority"] == "high" and first["sound"] == "default"
    assert first["channelId"] == "alerts"
    calm = _expo(lambda r: httpx.Response(200, json={"data": [{"status": "ok"}]}))
    calm.send([PushMessage("ExponentPushToken[z]", "t", "b", {}, False)])


def test_expo_outage_is_retryable():
    res = _expo(lambda r: httpx.Response(503)).send(
        [PushMessage("ExponentPushToken[z]", "t", "b", {}, True)]
    )
    assert isinstance(res[0], SendError)


def test_unregistered_device_is_removed(subscribers, run_daily):
    class Gone:
        def send(self, messages):
            return [InvalidRecipient("DeviceNotRegistered")] * len(messages)

    run_daily(push=Gone(), email=LogEmailSender())
    with SessionLocal() as db:
        assert db.scalar(select(DeviceToken)) is None
    push = next(n for n in notes_for("a@example.com") if n.channel == Channel.push)
    assert push.status == NotificationStatus.failed


# ------------------------------------------------------------------ scheduler
def test_scheduler_has_delivery_job_and_budget_warning(monkeypatch, caplog):
    from app import worker
    from app.core.config import get_settings

    jobs = {j.id: j for j in worker.build_scheduler().get_jobs()}
    assert jobs["deliver"].trigger.interval.total_seconds() == 60
    s = get_settings()
    assert s.recall_poll_minutes + 3 <= s.alert_target_minutes
    monkeypatch.setattr(s, "recall_poll_minutes", 14)
    with caplog.at_level("WARNING"):
        worker.check_alert_budget()
    assert "alert target" in caplog.text
