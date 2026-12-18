"""Push and email senders. Production uses Expo push and SMTP; "log" senders only log."""

import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

import httpx

from app.core.config import get_settings

log = logging.getLogger("mediguide.notify")


class SendError(Exception):
    """Temporary failure: retry later."""


class InvalidRecipient(Exception):
    """Permanent failure for this address or device token: do not retry it."""


@dataclass
class PushMessage:
    token: str
    title: str
    body: str
    data: dict
    urgent: bool


@dataclass
class EmailOut:
    to: str
    subject: str
    text: str


class PushSender(Protocol):
    def send(self, messages: list[PushMessage]) -> list[Exception | None]: ...


class EmailSender(Protocol):
    def send(self, message: EmailOut) -> None: ...


@dataclass
class LogPushSender:
    sent: list[PushMessage] = field(default_factory=list)

    def send(self, messages: list[PushMessage]) -> list[Exception | None]:
        for m in messages:
            log.info("push (log only) to %s…: %s", m.token[:12], m.title)
        self.sent.extend(messages)
        return [None] * len(messages)


@dataclass
class LogEmailSender:
    sent: list[EmailOut] = field(default_factory=list)

    def send(self, message: EmailOut) -> None:
        log.info("email (log only) to %s: %s", message.to, message.subject)
        self.sent.append(message)


class ExpoPushSender:
    """Expo push service (React Native app). One HTTP call per batch of up to 100."""

    def __init__(self, http: httpx.Client | None = None) -> None:
        s = get_settings()
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if s.expo_access_token:
            headers["Authorization"] = f"Bearer {s.expo_access_token}"
        self.url = s.expo_push_url
        self.http = http or httpx.Client(timeout=15, headers=headers)

    def send(self, messages: list[PushMessage]) -> list[Exception | None]:
        results: list[Exception | None] = []
        for i in range(0, len(messages), 100):
            batch = messages[i : i + 100]
            payload = [
                {
                    k: v
                    for k, v in {
                        "to": m.token,
                        "title": m.title,
                        "body": m.body,
                        "data": m.data,
                        "priority": "high" if m.urgent else "default",
                        "sound": "default" if m.urgent else None,
                        "channelId": "alerts" if m.urgent else "digest",
                    }.items()
                    if v is not None
                }
                for m in batch
            ]
            try:
                r = self.http.post(self.url, json=payload)
                r.raise_for_status()
                tickets = r.json().get("data", [])
            except (httpx.HTTPError, ValueError) as exc:
                results.extend([SendError(str(exc))] * len(batch))
                continue
            for ticket in tickets + [None] * (len(batch) - len(tickets)):
                if ticket is None:
                    results.append(SendError("no ticket returned"))
                elif ticket.get("status") == "ok":
                    results.append(None)
                elif (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
                    results.append(InvalidRecipient("DeviceNotRegistered"))
                else:
                    results.append(SendError(ticket.get("message", "push error")))
        return results


class SmtpEmailSender:
    def send(self, message: EmailOut) -> None:
        s = get_settings()
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = s.email_from, message.to, message.subject
        msg.set_content(message.text)
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                if s.smtp_starttls:
                    smtp.starttls()
                if s.smtp_username:
                    smtp.login(s.smtp_username, s.smtp_password or "")
                smtp.send_message(msg)
        except smtplib.SMTPRecipientsRefused as exc:
            raise InvalidRecipient(str(exc)) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise SendError(str(exc)) from exc


def get_push_sender() -> PushSender:
    return ExpoPushSender() if get_settings().push_provider == "expo" else LogPushSender()


def get_email_sender() -> EmailSender:
    return SmtpEmailSender() if get_settings().email_provider == "smtp" else LogEmailSender()
