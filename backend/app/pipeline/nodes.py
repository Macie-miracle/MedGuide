"""The pipeline's nodes, one per agent. Each node writes an audit row for every item it
handles, so a pharmacist can trace any digest entry back to its source and model output."""

import logging
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import TypedDict
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import specs
from app.agents.llm import LLM
from app.agents.tools import make_handler
from app.core import audit
from app.core.config import get_settings
from app.models import (
    AtcCode,
    Brand,
    Icd11Entity,
    Manufacturer,
    Medicine,
    MedicineAtc,
    NewsItem,
    NewsItemIcd,
    PipelineRun,
    RawItem,
    ReviewTask,
    Source,
    TrendReport,
)
from app.models.enums import (
    ActorType,
    ClaimType,
    Confidence,
    EventType,
    NewsStatus,
    ReviewReason,
    RunKind,
    SourceKind,
    SourceTrust,
    TrendPeriod,
)
from app.notify.matching import queue_for_item
from app.pipeline.fetchers import FetchError, fetch_source

log = logging.getLogger("mediguide.pipeline")

CLINICAL_EVENTS = {EventType.new_indication, EventType.safety_warning}
ENTITY = "news_item"


class PipelineState(TypedDict, total=False):
    raw_item_ids: list[str]
    items: dict[str, dict]  # news_item id -> working data passed between agents


@dataclass
class RunContext:
    db: Session
    llm: LLM
    http: httpx.Client
    run: PipelineRun
    stats: Counter = field(default_factory=Counter)

    @property
    def run_id(self) -> uuid.UUID:
        return self.run.id

    def audit_agent(
        self,
        agent: str,
        action: str,
        *,
        entity_type=None,
        entity_id=None,
        model=None,
        prompt_version=None,
        input_ref=None,
        output=None,
    ) -> None:
        audit.record(
            self.db,
            actor_type=ActorType.agent,
            actor=agent,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            run_id=self.run_id,
            model=model,
            prompt_version=prompt_version,
            input_ref=input_ref,
            output=output,
        )

    def fail_item(self, agent: str, entity_type: str, entity_id, exc: Exception) -> None:
        self.db.rollback()
        self.stats["errors"] += 1
        log.warning("%s failed on %s %s: %s", agent, entity_type, entity_id, exc)
        self.audit_agent(
            agent,
            "agent.error",
            entity_type=entity_type,
            entity_id=entity_id,
            output={"error": f"{type(exc).__name__}: {exc}"[:500]},
        )
        self.db.commit()


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _live(items: dict[str, dict]) -> list[tuple[str, dict]]:
    return [(k, v) for k, v in items.items() if not v.get("dropped")]


# --- 1. Collector ----------------------------------------------------------------------
def collect(ctx: RunContext, state: PipelineState) -> PipelineState:
    stmt = select(Source).where(Source.enabled.is_(True), Source.robots_checked.is_(True))
    if ctx.run.kind == RunKind.recall_fast:
        stmt = stmt.where(Source.kind == SourceKind.recall_feed)
    raw_ids: list[str] = []
    for source in ctx.db.scalars(stmt.order_by(Source.name)).all():
        now = datetime.now(UTC)
        try:
            docs = fetch_source(ctx.http, source)
        except FetchError as exc:
            source.last_error, source.last_fetched_at = str(exc)[:500], now
            ctx.stats["sources_failed"] += 1
            ctx.audit_agent(
                "collector",
                "collector.error",
                entity_type="source",
                entity_id=source.id,
                prompt_version=specs.COLLECTOR_VERSION,
                output={"error": str(exc)[:500]},
            )
            ctx.db.commit()
            continue
        new = dupes = 0
        for doc in docs:
            h = doc.content_hash
            if ctx.db.scalar(select(RawItem.id).where(RawItem.content_hash == h)):
                dupes += 1
                continue
            raw = RawItem(
                source_id=source.id,
                run_id=ctx.run_id,
                url=doc.url,
                content_hash=h,
                title=doc.title,
                body=doc.body,
                published_hint=doc.published,
                fetched_at=now,
            )
            ctx.db.add(raw)
            ctx.db.flush()
            raw_ids.append(str(raw.id))
            new += 1
        source.last_error, source.last_fetched_at = None, now
        ctx.stats["sources_ok"] += 1
        ctx.stats["documents_new"] += new
        ctx.stats["documents_seen_before"] += dupes
        ctx.audit_agent(
            "collector",
            "collector.fetch",
            entity_type="source",
            entity_id=source.id,
            prompt_version=specs.COLLECTOR_VERSION,
            input_ref={"url": source.url, "method": source.method.value},
            output={"documents": len(docs), "new": new, "seen_before": dupes},
        )
        ctx.db.commit()
    log.info("collector: %d new documents", len(raw_ids))
    return {"raw_item_ids": raw_ids, "items": {}}


# --- 2. Extractor ----------------------------------------------------------------------
def _document(raw: RawItem) -> str:
    return f"Title: {raw.title or ''}\nURL: {raw.url}\n\n{raw.body or ''}"


def extract(ctx: RunContext, state: PipelineState) -> PipelineState:
    items: dict[str, dict] = {}
    for raw_id in state.get("raw_item_ids", []):
        raw = ctx.db.get(RawItem, uuid.UUID(raw_id))
        source = ctx.db.get(Source, raw.source_id)
        try:
            payload = {
                "source": {
                    "name": source.name,
                    "kind": source.kind.value,
                    "trust": source.trust.value,
                },
                "source_document": _document(raw),
            }
            res = ctx.llm.run(specs.EXTRACTOR, payload)
            out = res.output
            ref = {"raw_item_id": raw_id, "content_hash": raw.content_hash}
            if not out.get("relevant") or not out.get("event_type"):
                ctx.stats["documents_irrelevant"] += 1
                ctx.audit_agent(
                    "extractor",
                    "agent.extract.skipped",
                    entity_type="raw_item",
                    entity_id=raw.id,
                    model=res.model,
                    prompt_version=specs.EXTRACTOR.version,
                    input_ref=ref,
                    output=out,
                )
                ctx.db.commit()
                continue
            marketing = (
                source.trust == SourceTrust.marketing
                or out["claim_type"] == ClaimType.marketing_claim.value
            )
            news = NewsItem(
                raw_item_id=raw.id,
                event_type=EventType(out["event_type"]),
                drug_name=(out.get("drug_name") or "").strip().lower() or None,
                brand_name=out.get("brand_name"),
                region=(out.get("region") or "")[:8].upper() or source.region,
                event_date=_parse_date(out.get("event_date")) or raw.published_hint,
                source_url=raw.url,
                confidence=Confidence.low,  # provisional until the verifier runs
                claim_type=ClaimType.marketing_claim if marketing else ClaimType.regulatory_fact,
                is_sponsored=source.trust == SourceTrust.marketing,
                status=NewsStatus.new,
            )
            ctx.db.add(news)
            ctx.db.flush()
            ctx.audit_agent(
                "extractor",
                "agent.extract",
                entity_type=ENTITY,
                entity_id=news.id,
                model=res.model,
                prompt_version=specs.EXTRACTOR.version,
                input_ref=ref,
                output=out,
            )
            ctx.db.commit()
            ctx.stats["items_extracted"] += 1
            items[str(news.id)] = {
                "raw_item_id": raw_id,
                "source_id": str(source.id),
                "extraction": out,
                "key_facts": out.get("key_facts", [])[:5],
            }
        except Exception as exc:  # one bad document must not stop the run
            ctx.fail_item("extractor", "raw_item", raw.id, exc)
    return {"items": items}


# --- 3. Verifier -----------------------------------------------------------------------
def _candidates(ctx: RunContext, news: NewsItem, source_id: uuid.UUID) -> list[dict]:
    since = datetime.now(UTC) - timedelta(days=get_settings().corroboration_days)
    if not news.drug_name:
        return []
    rows = ctx.db.execute(
        select(NewsItem, Source)
        .join(RawItem, RawItem.id == NewsItem.raw_item_id)
        .join(Source, Source.id == RawItem.source_id)
        .where(
            NewsItem.id != news.id,
            NewsItem.drug_name == news.drug_name,
            NewsItem.event_type == news.event_type,
            NewsItem.status != NewsStatus.rejected,
            NewsItem.created_at >= since,
            Source.id != source_id,
        )
        .order_by(NewsItem.created_at)
        .limit(5)
    ).all()
    return [
        {
            "id": str(n.id),
            "source": s.name,
            "trust": s.trust.value,
            "url": n.source_url,
            "event_date": n.event_date.isoformat() if n.event_date else None,
            "headline": (n.headline or {}).get("en"),
        }
        for n, s in rows
    ]


def confidence_for(
    trust: SourceTrust, supported: bool, corroborated_by_official: bool, marketing: bool
) -> Confidence:
    """verifier-rules-v1: the model checks grounding; these rules set the confidence."""
    if not supported or marketing or trust == SourceTrust.marketing:
        return Confidence.low
    if trust == SourceTrust.official or corroborated_by_official:
        return Confidence.high
    return Confidence.medium


def verify(ctx: RunContext, state: PipelineState) -> PipelineState:
    items = dict(state.get("items", {}))
    for news_id, data in _live(items):
        news = ctx.db.get(NewsItem, uuid.UUID(news_id))
        raw = ctx.db.get(RawItem, news.raw_item_id)
        source = ctx.db.get(Source, raw.source_id)
        try:
            cands = _candidates(ctx, news, source.id)
            res = ctx.llm.run(
                specs.VERIFIER,
                {
                    "extraction": data["extraction"],
                    "source_document": _document(raw),
                    "candidates": cands,
                },
            )
            out = res.output
            by_id = {c["id"]: c for c in cands}
            by_url = {c["url"]: c for c in cands}
            dup = by_id.get(out.get("duplicate_of") or "")
            if dup:
                original = ctx.db.get(NewsItem, uuid.UUID(dup["id"]))
                if not original.second_source_url:
                    original.second_source_url = news.source_url
                news.status = NewsStatus.rejected
                data["dropped"] = True
                ctx.stats["items_merged_duplicate"] += 1
                ctx.audit_agent(
                    "verifier",
                    "verifier.merged_duplicate",
                    entity_type=ENTITY,
                    entity_id=news.id,
                    model=res.model,
                    prompt_version=specs.VERIFIER.version,
                    input_ref={"candidates": [c["id"] for c in cands]},
                    output={**out, "merged_into": dup["id"]},
                )
                ctx.db.commit()
                continue
            corro = by_url.get(out.get("corroborated_by_url") or "")
            if corro:
                news.second_source_url = corro["url"]
            news.confidence = confidence_for(
                source.trust,
                bool(out.get("supported")),
                bool(corro and corro["trust"] == SourceTrust.official.value),
                news.claim_type == ClaimType.marketing_claim,
            )
            data["verifier_notes"] = out.get("notes")
            ctx.audit_agent(
                "verifier",
                "agent.verify",
                entity_type=ENTITY,
                entity_id=news.id,
                model=res.model,
                prompt_version=specs.VERIFIER.version,
                input_ref={"candidates": [c["id"] for c in cands]},
                output={
                    **out,
                    "confidence": news.confidence.value,
                    "rules": specs.VERIFIER_RULES_VERSION,
                },
            )
            ctx.db.commit()
        except Exception as exc:
            data["dropped"] = True
            ctx.fail_item("verifier", ENTITY, news_id, exc)
    return {"items": items}


# --- 4. Classifier ---------------------------------------------------------------------
def _medicine_atc(ctx: RunContext, medicine_id: uuid.UUID) -> list[str]:
    return list(
        ctx.db.scalars(select(MedicineAtc.atc_code).where(MedicineAtc.medicine_id == medicine_id))
    )


def classify(ctx: RunContext, state: PipelineState) -> PipelineState:
    items = dict(state.get("items", {}))
    tools = make_handler(ctx.db)
    for news_id, data in _live(items):
        news = ctx.db.get(NewsItem, uuid.UUID(news_id))
        ex = data["extraction"]
        try:
            res = ctx.llm.run(
                specs.CLASSIFIER,
                {
                    "event": {
                        k: ex.get(k)
                        for k in (
                            "event_type",
                            "drug_name",
                            "brand_name",
                            "manufacturer",
                            "region",
                            "event_date",
                            "recall_class",
                        )
                    },
                    "key_facts": data["key_facts"],
                },
                tools,
            )
            out = res.output
            # Never trust ids or codes the model returns without checking them.
            med = None
            try:
                med = (
                    ctx.db.get(Medicine, uuid.UUID(out["medicine_id"]))
                    if out.get("medicine_id")
                    else None
                )
            except ValueError:
                med = None
            news.medicine_id = med.id if med else None
            atc = out.get("atc_code")
            if med:
                codes = _medicine_atc(ctx, med.id)
                if atc not in codes:
                    atc = max(codes, key=len) if codes else None
            elif atc and not ctx.db.get(AtcCode, atc):
                atc = None
            news.atc_code = atc
            ctx.db.query(NewsItemIcd).filter(NewsItemIcd.news_item_id == news.id).delete()
            icd_ok = [
                c for c in dict.fromkeys(out.get("icd11_codes", [])) if ctx.db.get(Icd11Entity, c)
            ]
            for code in icd_ok:
                ctx.db.add(NewsItemIcd(news_item_id=news.id, icd11_code=code))
            news.is_urgent = bool(out.get("is_urgent")) or ex.get("recall_class") == "I"
            if ex.get("manufacturer"):
                news.manufacturer_id = ctx.db.scalar(
                    select(Manufacturer.id).where(
                        func.lower(Manufacturer.name) == ex["manufacturer"].strip().lower()
                    )
                )
            if med and news.brand_name:
                sponsored = ctx.db.scalar(
                    select(Brand.is_sponsored).where(
                        Brand.medicine_id == med.id,
                        func.lower(Brand.brand_name) == news.brand_name.lower(),
                    )
                )
                news.is_sponsored = news.is_sponsored or bool(sponsored)
            data["clinical_change"] = (
                bool(out.get("clinical_change")) or news.event_type in CLINICAL_EVENTS
            )
            ctx.audit_agent(
                "classifier",
                "agent.classify",
                entity_type=ENTITY,
                entity_id=news.id,
                model=res.model,
                prompt_version=specs.CLASSIFIER.version,
                input_ref={"tool_calls": res.tool_calls},
                output={
                    **out,
                    "accepted": {
                        "medicine_id": str(med.id) if med else None,
                        "atc_code": atc,
                        "icd11_codes": icd_ok,
                        "is_urgent": news.is_urgent,
                        "clinical_change": data["clinical_change"],
                    },
                },
            )
            ctx.db.commit()
        except Exception as exc:
            data["dropped"] = True
            ctx.fail_item("classifier", ENTITY, news_id, exc)
    return {"items": items}


# --- 5. Summarizer ---------------------------------------------------------------------
def _clean(text: dict | None) -> dict | None:
    return {k: v.strip() for k, v in (text or {}).items() if v and v.strip()} or None


def summarize(ctx: RunContext, state: PipelineState) -> PipelineState:
    items = dict(state.get("items", {}))
    for news_id, data in _live(items):
        news = ctx.db.get(NewsItem, uuid.UUID(news_id))
        source = ctx.db.get(Source, uuid.UUID(data["source_id"]))
        try:
            res = ctx.llm.run(
                specs.SUMMARIZER,
                {
                    "event": {
                        "event_type": news.event_type.value,
                        "drug_name": news.drug_name,
                        "brand_name": news.brand_name,
                        "region": news.region,
                        "event_date": news.event_date.isoformat() if news.event_date else None,
                        "source_name": source.name,
                        "confidence": news.confidence.value,
                        "is_sponsored": news.is_sponsored,
                    },
                    "key_facts": data["key_facts"],
                },
            )
            out = res.output
            news.headline = _clean(out.get("headline"))
            news.summary_pro = _clean(out.get("summary_pro"))
            news.summary_plain = _clean(out.get("summary_plain"))
            ctx.audit_agent(
                "summarizer",
                "agent.summarize",
                entity_type=ENTITY,
                entity_id=news.id,
                model=res.model,
                prompt_version=specs.SUMMARIZER.version,
                output=out,
            )
            ctx.db.commit()
        except Exception as exc:
            data["dropped"] = True
            ctx.fail_item("summarizer", ENTITY, news_id, exc)
    return {"items": items}


# --- 6. Publisher (review gate) --------------------------------------------------------
def gate_reasons(news: NewsItem, clinical_change: bool) -> list[ReviewReason]:
    """publisher-gate-v1. Any reason sends the item to a pharmacist before publishing."""
    reasons = []
    if news.is_sponsored or news.claim_type == ClaimType.marketing_claim:
        reasons.append(ReviewReason.sponsored)
    if clinical_change:
        reasons.append(ReviewReason.clinical_change)
    if news.confidence != Confidence.high:
        reasons.append(ReviewReason.low_confidence)
    if not news.summary_plain or not news.headline:
        reasons.append(ReviewReason.low_confidence)
    return list(dict.fromkeys(reasons))


def publish(ctx: RunContext, state: PipelineState) -> PipelineState:
    items = dict(state.get("items", {}))
    for news_id, data in _live(items):
        news = ctx.db.get(NewsItem, uuid.UUID(news_id))
        try:
            reasons = gate_reasons(news, data.get("clinical_change", False))
            if reasons:
                news.status = NewsStatus.in_review
                ctx.db.add(
                    ReviewTask(
                        entity_type=ENTITY,
                        entity_id=news.id,
                        reason=reasons[0],
                        proposed_change={
                            "action": "publish",
                            "reasons": [r.value for r in reasons],
                            "headline": news.headline,
                            "verifier_notes": data.get("verifier_notes"),
                            "run_id": str(ctx.run_id),
                            "proposed_by": "agent:publisher",
                        },
                    )
                )
                ctx.stats["items_held_for_review"] += 1
                action, out = "publisher.hold", {"reasons": [r.value for r in reasons]}
            else:
                news.status = NewsStatus.published
                news.published_at = datetime.now(UTC)
                ctx.db.flush()
                ctx.stats["items_published"] += 1
                queued = queue_for_item(ctx.db, news)
                ctx.stats["notifications_queued"] += queued
                action, out = (
                    "publisher.publish",
                    {
                        "is_urgent": news.is_urgent,
                        "notifications_queued": queued,
                    },
                )
                if news.is_urgent:
                    # Urgent items go out at once; a pharmacist double-checks afterwards.
                    ctx.db.add(
                        ReviewTask(
                            entity_type=ENTITY,
                            entity_id=news.id,
                            reason=ReviewReason.post_publish,
                            proposed_change={
                                "action": "check_published",
                                "headline": news.headline,
                                "run_id": str(ctx.run_id),
                                "proposed_by": "agent:publisher",
                            },
                        )
                    )
                    ctx.stats["alerts_queued"] += 1
                    ctx.audit_agent(
                        "publisher",
                        "alert.queued",
                        entity_type=ENTITY,
                        entity_id=news.id,
                        prompt_version=specs.PUBLISHER_VERSION,
                        output={
                            "atc_code": news.atc_code,
                            "medicine_id": str(news.medicine_id) if news.medicine_id else None,
                        },
                    )
            ctx.audit_agent(
                "publisher",
                action,
                entity_type=ENTITY,
                entity_id=news.id,
                prompt_version=specs.PUBLISHER_VERSION,
                output=out,
            )
            ctx.db.commit()
        except Exception as exc:
            ctx.fail_item("publisher", ENTITY, news_id, exc)
    return {"items": items}


# --- 7. Trend analyst ------------------------------------------------------------------
def local_week_start(now: datetime | None = None) -> date:
    tz = ZoneInfo(get_settings().timezone)
    today = (now or datetime.now(UTC)).astimezone(tz).date()
    return today - timedelta(days=today.weekday())


def week_metrics(db: Session, start: date) -> dict:
    tz = ZoneInfo(get_settings().timezone)
    lo = datetime.combine(start, time.min, tz)
    hi = lo + timedelta(days=7)
    rows = db.scalars(
        select(NewsItem).where(
            NewsItem.created_at >= lo,
            NewsItem.created_at < hi,
            NewsItem.status.in_([NewsStatus.published, NewsStatus.in_review]),
        )
    ).all()
    return {
        "total": len(rows),
        "urgent": sum(1 for n in rows if n.is_urgent),
        "by_event_type": dict(Counter(n.event_type.value for n in rows)),
        "by_atc_group": dict(Counter(n.atc_code[0] for n in rows if n.atc_code)),
        "top_medicines": dict(Counter(n.drug_name for n in rows if n.drug_name).most_common(5)),
    }


def trend(ctx: RunContext, state: PipelineState) -> PipelineState:
    start = local_week_start()
    try:
        now, before = week_metrics(ctx.db, start), week_metrics(ctx.db, start - timedelta(7))
        res = ctx.llm.run(
            specs.TREND_ANALYST,
            {
                "period": {"kind": "week", "start": start.isoformat()},
                "this_period": now,
                "previous_period": before,
            },
        )
        report = ctx.db.scalar(
            select(TrendReport).where(
                TrendReport.period == TrendPeriod.week, TrendReport.period_start == start
            )
        )
        if report is None:
            report = TrendReport(period=TrendPeriod.week, period_start=start, metrics=now)
            ctx.db.add(report)
        report.metrics = {**now, "previous": before, "highlights": res.output.get("highlights", [])}
        report.narrative = _clean(res.output.get("narrative"))
        ctx.db.flush()
        ctx.audit_agent(
            "trend_analyst",
            "agent.trend",
            entity_type="trend_report",
            entity_id=report.id,
            model=res.model,
            prompt_version=specs.TREND_ANALYST.version,
            input_ref={"week_start": start.isoformat()},
            output=res.output,
        )
        ctx.db.commit()
        ctx.stats["trend_reports_updated"] += 1
    except Exception as exc:
        ctx.fail_item("trend_analyst", "trend_report", None, exc)
    return {}
