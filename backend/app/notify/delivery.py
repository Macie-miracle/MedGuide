"""Send queued notifications. Urgent ones go first; failures retry with backoff."""

import logging
from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.api.v1.health import DISCLAIMER
from app.core.config import get_settings
from app.models import AppUser, DeviceToken, NewsItem, Notification, RawItem
from app.models.enums import Channel, NotificationStatus, Role
from app.notify.senders import (
    EmailOut,
    EmailSender,
    InvalidRecipient,
    PushMessage,
    PushSender,
    get_email_sender,
    get_push_sender,
)
from app.services.i18n import pick

log = logging.getLogger("mediguide.notify")
URGENT = {"en": "Urgent", "km": "បន្ទាន់"}
MANAGE = {"en": "Manage your alerts", "km": "គ្រប់គ្រងការជូនដំណឹង"}


def _text(n: NewsItem, user: AppUser) -> tuple[str, str]:
    lang = user.locale if user.locale in ("en", "km") else "en"
    summary = n.summary_plain if user.role == Role.public else (n.summary_pro or n.summary_plain)
    title = pick(n.headline, lang) or n.event_type.value.replace("_", " ").capitalize()
    if n.is_urgent:
        title = f"{pick(URGENT, lang)}: {title}"
    return title, pick(summary, lang) or ""


def _email(n: NewsItem, user: AppUser) -> EmailOut:
    s = get_settings()
    lang = user.locale if user.locale in ("en", "km") else "en"
    title, body = _text(n, user)
    sources = "\n".join(f"- {u}" for u in (n.source_url, n.second_source_url) if u)
    text = (
        f"{title}\n\n{body}\n\nSources:\n{sources}\n\n"
        f"{s.app_base_url}/digest/{n.id}\n\n{pick(DISCLAIMER, lang)}\n"
        f"{pick(MANAGE, lang)}: {s.app_base_url}/settings/alerts\n"
    )
    return EmailOut(to=user.email, subject=f"MediGuide: {title}", text=text)


def _backoff(note: Notification) -> timedelta:
    base = 30 if note.is_urgent else 120  # seconds
    return timedelta(seconds=base * 2 ** max(note.attempts - 1, 0))


def deliver_pending(
    db: Session,
    push: PushSender | None = None,
    email: EmailSender | None = None,
    *,
    limit: int = 500,
    urgent_only: bool = False,
) -> Counter:
    """Deliver due notifications and commit. Returns counts by outcome."""
    s = get_settings()
    push, email = push or get_push_sender(), email or get_email_sender()
    now = datetime.now(UTC)
    stmt = (
        select(Notification)
        .where(
            Notification.status == NotificationStatus.queued,
            or_(Notification.next_attempt_at.is_(None), Notification.next_attempt_at <= now),
        )
        .order_by(Notification.is_urgent.desc(), Notification.queued_at)
        .limit(limit)
        .with_for_update(skip_locked=True)  # two workers never send the same row
    )
    if urgent_only:
        stmt = stmt.where(Notification.is_urgent.is_(True))
    stats: Counter = Counter()
    for note in db.scalars(stmt).all():
        user = db.get(AppUser, note.user_id)
        item = db.get(NewsItem, note.news_item_id)
        note.attempts += 1
        error: Exception | None = None
        try:
            if note.channel == Channel.in_app:
                pass  # stored already; the app reads /me/notifications
            elif note.channel == Channel.email:
                email.send(_email(item, user))
            else:
                tokens = list(db.scalars(select(DeviceToken).where(DeviceToken.user_id == user.id)))
                if not tokens:
                    raise InvalidRecipient("no device registered")
                title, body = _text(item, user)
                data = {
                    "news_item_id": str(item.id),
                    "event_type": item.event_type.value,
                    "urgent": item.is_urgent,
                }
                results = push.send(
                    [PushMessage(t.token, title, body[:240], data, item.is_urgent) for t in tokens]
                )
                for t, res in zip(tokens, results, strict=True):
                    if isinstance(res, InvalidRecipient):
                        db.execute(delete(DeviceToken).where(DeviceToken.id == t.id))
                        stats["device_tokens_removed"] += 1
                if all(r is not None for r in results):
                    error = next(
                        (r for r in results if not isinstance(r, InvalidRecipient)), results[0]
                    )
        except Exception as exc:  # noqa: BLE001 - any sender failure is recorded and retried
            error = exc
        if error is None:
            note.status, note.sent_at, note.last_error = NotificationStatus.sent, now, None
            stats[f"sent_{note.channel.value}"] += 1
        elif isinstance(error, InvalidRecipient) or note.attempts >= s.notify_max_attempts:
            note.status, note.last_error = NotificationStatus.failed, str(error)[:500]
            stats["failed"] += 1
        else:
            note.last_error = str(error)[:500]
            note.next_attempt_at = now + _backoff(note)
            stats["retry_later"] += 1
    db.commit()
    if stats:
        log.info("delivery: %s", dict(stats))
    return stats


def alert_latency_minutes(db: Session, note: Notification) -> float | None:
    """Minutes from first fetching the source document to sending this notification."""
    if note.sent_at is None:
        return None
    fetched = db.scalar(
        select(RawItem.fetched_at)
        .join(NewsItem, NewsItem.raw_item_id == RawItem.id)
        .where(NewsItem.id == note.news_item_id)
    )
    return (note.sent_at - fetched).total_seconds() / 60 if fetched else None
