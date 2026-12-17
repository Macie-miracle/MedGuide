"""Fetch documents from approved sources over an API (JSON), RSS/Atom or a web page.

Every fetch honours robots.txt for our user agent. Fetched text is untrusted data: it is
stored and handed to the agents as content, never as instructions.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx

from app.core.config import get_settings
from app.models import Source
from app.models.enums import FetchMethod

MAX_BODY_CHARS = 20_000
MAX_DOCS_PER_FETCH = 50


class FetchError(Exception):
    pass


class RobotsDisallowed(FetchError):
    pass


@dataclass
class FetchedDoc:
    url: str
    title: str | None
    body: str
    published: date | None = None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(f"{self.url}\n{self.title or ''}\n{self.body}".encode()).hexdigest()


def make_http_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        headers={"User-Agent": s.fetch_user_agent},
        timeout=s.fetch_timeout_seconds,
        follow_redirects=True,
        transport=transport,
    )


def robots_allows(http: httpx.Client, url: str) -> bool:
    """True if robots.txt allows our agent to fetch `url`. A missing robots.txt allows."""
    parts = urlsplit(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    try:
        r = http.get(robots_url)
    except httpx.HTTPError:
        return False  # can't confirm: be conservative
    if r.status_code in (401, 403):
        return False
    if r.status_code >= 400:
        return True
    rp = RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(get_settings().fetch_user_agent, url)


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(value[:10] if fmt == "%Y-%m-%d" else value[:8], fmt).date()
        except ValueError:
            pass
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError):
        return None


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "noscript"}

    def __init__(self) -> None:
        super().__init__()
        self.title: str | None = None
        self.parts: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        if self._in_title:
            self.title = (self.title or "") + text
        elif not self._skip:
            self.parts.append(text)


def html_to_text(html: str) -> tuple[str | None, str]:
    p = _TextExtractor()
    p.feed(html)
    return p.title, "\n".join(p.parts)


def _api_docs(source: Source, payload) -> list[FetchedDoc]:
    """JSON APIs. Supports openFDA-style `results` and a generic list of {title,url,body,date}."""
    rows = (
        payload.get("results", payload.get("items", [])) if isinstance(payload, dict) else payload
    )
    docs = []
    for row in rows[:MAX_DOCS_PER_FETCH]:
        if not isinstance(row, dict):
            continue
        if "recall_number" in row or "reason_for_recall" in row:  # openFDA enforcement report
            ident = row.get("recall_number") or row.get("event_id") or ""
            title = f"Recall {ident}: {row.get('product_description', '')[:160]}"
            body = json.dumps(row, ensure_ascii=False, sort_keys=True)
            url = f"{source.url}#{ident}" if ident else source.url
            published = _parse_date(row.get("report_date") or row.get("recall_initiation_date"))
        else:
            title = row.get("title")
            body = row.get("body") or row.get("summary") or json.dumps(row, ensure_ascii=False)
            url = row.get("url") or source.url
            published = _parse_date(row.get("date") or row.get("published"))
        docs.append(
            FetchedDoc(url=url, title=title, body=body[:MAX_BODY_CHARS], published=published)
        )
    return docs


def _rss_docs(source: Source, text: str) -> list[FetchedDoc]:
    feed = feedparser.parse(text)
    docs = []
    for e in feed.entries[:MAX_DOCS_PER_FETCH]:
        summary = e.get("summary") or ""
        _, body = html_to_text(summary) if "<" in summary else (None, summary)
        docs.append(
            FetchedDoc(
                url=urljoin(source.url, e.get("link") or source.url),
                title=e.get("title"),
                body=body[:MAX_BODY_CHARS],
                published=_parse_date(e.get("published") or e.get("updated")),
            )
        )
    return docs


def fetch_source(http: httpx.Client, source: Source) -> list[FetchedDoc]:
    """Fetch one source. Raises FetchError (or RobotsDisallowed) on failure."""
    if not robots_allows(http, source.url):
        raise RobotsDisallowed(f"robots.txt disallows {source.url}")
    try:
        r = http.get(source.url)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc
    if source.method == FetchMethod.api:
        try:
            return _api_docs(source, r.json())
        except ValueError as exc:
            raise FetchError("API did not return JSON") from exc
    if source.method == FetchMethod.rss:
        return _rss_docs(source, r.text)
    title, body = html_to_text(r.text)
    return [FetchedDoc(url=str(r.url), title=title, body=body[:MAX_BODY_CHARS])]
