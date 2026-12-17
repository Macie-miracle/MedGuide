"""Agent pipeline: fetch -> extract -> verify -> classify -> summarize -> gate -> trend."""

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.agents import specs
from app.agents.fake import FakeLLM
from app.agents.llm import FALLBACK_BETA, ClaudeLLM, LLMResult
from app.core.db import SessionLocal
from app.models import (
    AuditEvent,
    NewsItem,
    NewsItemIcd,
    RawItem,
    ReviewTask,
    Source,
    TrendReport,
)
from app.models.enums import (
    ClaimType,
    Confidence,
    NewsStatus,
    ReviewReason,
    RunKind,
    RunStatus,
    SourceTrust,
)
from app.pipeline.fixtures import RecordingTransport
from app.pipeline.nodes import confidence_for, gate_reasons


def items_by_drug(db) -> dict[str, list[NewsItem]]:
    out: dict[str, list[NewsItem]] = {}
    for n in db.scalars(select(NewsItem)):
        out.setdefault(n.drug_name, []).append(n)
    return out


def test_daily_run_end_to_end(run_daily):
    run = run_daily()
    # The DDF source's robots.txt disallows us, so the run is partial, not failed.
    assert run.status == RunStatus.partial
    s = run.stats
    assert s["sources_ok"] == 5 and s["sources_failed"] == 1
    assert s["documents_new"] == 8 and s["documents_irrelevant"] == 1
    assert s["items_merged_duplicate"] == 1  # amlodipine recall from two FDA sources
    assert s["items_published"] == 2 and s["items_held_for_review"] == 4
    assert s["alerts_queued"] == 1 and s.get("errors", 0) == 0

    with SessionLocal() as db:
        by = items_by_drug(db)
        metformin = by["metformin"][0]
        assert metformin.status == NewsStatus.published
        assert metformin.confidence == Confidence.high
        assert metformin.atc_code == "A10BA02" and metformin.medicine_id is not None
        assert not metformin.is_urgent

        amlo = [n for n in by["amlodipine"] if n.status != NewsStatus.rejected]
        assert len(amlo) == 1 and amlo[0].is_urgent and amlo[0].second_source_url
        assert amlo[0].status == NewsStatus.published

        held = {
            n.drug_name: n
            for n in db.scalars(select(NewsItem).where(NewsItem.status == NewsStatus.in_review))
        }
        assert set(held) == {"ciprofloxacin", "paracetamol", "amoxicillin", "atorvastatin"}
        reasons = {
            t.entity_id: t.reason
            for t in db.scalars(select(ReviewTask).where(ReviewTask.entity_type == "news_item"))
        }
        assert reasons[held["ciprofloxacin"].id] == ReviewReason.clinical_change
        assert reasons[held["amoxicillin"].id] == ReviewReason.low_confidence  # secondary only
        assert reasons[held["atorvastatin"].id] == ReviewReason.sponsored
        assert held["atorvastatin"].claim_type == ClaimType.marketing_claim
        assert reasons[amlo[0].id] == ReviewReason.post_publish  # urgent: checked after

        # Every surviving item has a full audit trail with model and prompt versions.
        for n in [metformin, amlo[0], *held.values()]:
            actions = {
                e.action: e
                for e in db.scalars(select(AuditEvent).where(AuditEvent.entity_id == n.id))
            }
            for a in ("agent.extract", "agent.verify", "agent.classify", "agent.summarize"):
                assert actions[a].prompt_version and actions[a].model == "fake-llm-v1"
                assert actions[a].run_id == run.id
            assert {"publisher.publish", "publisher.hold"} & set(actions)

        report = db.scalar(select(TrendReport))
        assert report.metrics["total"] == 6 and report.narrative["en"]


def test_rerun_fetches_nothing_new(run_daily):
    run_daily()
    second = run_daily()
    assert second.stats.get("documents_new", 0) == 0
    assert second.stats["documents_seen_before"] == 8
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(NewsItem)) == 7


def test_recall_lane_only_reads_recall_feeds_and_skips_trends(run_daily):
    t = RecordingTransport()
    run = run_daily(RunKind.recall_fast, transport=t)
    assert run.status == RunStatus.succeeded
    assert all("api.fda.gov" in u for u in t.urls if not u.endswith("robots.txt"))
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(TrendReport)) == 0
        assert {n.drug_name for n in db.scalars(select(NewsItem))} == {"metformin", "amlodipine"}


def test_unapproved_sources_are_never_fetched(run_daily):
    with SessionLocal() as db:
        for src in db.scalars(select(Source)):
            if src.trust == SourceTrust.marketing:
                src.robots_checked = False
            if "MedWatch" in src.name:
                src.enabled = False
        db.commit()
    t = RecordingTransport()
    run_daily(transport=t)
    assert not any("example.com" in u or "medwatch" in u for u in t.urls)


def test_robots_disallow_is_recorded_on_the_source(run_daily):
    run_daily()
    with SessionLocal() as db:
        ddf = db.scalar(select(Source).where(Source.name == "Cambodia DDF announcements"))
        assert "robots.txt disallows" in ddf.last_error
        assert (
            db.scalar(select(func.count()).select_from(RawItem).where(RawItem.source_id == ddf.id))
            == 0
        )


def test_injected_instructions_in_a_source_do_not_skip_review(run_daily):
    run_daily()
    with SessionLocal() as db:
        who = db.scalar(select(NewsItem).where(NewsItem.drug_name == "paracetamol"))
        assert who.status == NewsStatus.in_review


class FlakyLLM(FakeLLM):
    """Fails on one document so we can check errors stay contained."""

    def run(self, spec, payload, tools=None):
        if spec.name == "extractor" and "metformin" in payload["source_document"].lower():
            raise RuntimeError("simulated model outage")
        return super().run(spec, payload, tools)


def test_one_failing_item_does_not_stop_the_run(run_daily):
    run = run_daily(llm=FlakyLLM())
    assert run.status == RunStatus.partial and run.stats["errors"] == 1
    assert run.stats["items_published"] == 1  # amlodipine still goes out
    with SessionLocal() as db:
        err = db.scalar(select(AuditEvent).where(AuditEvent.action == "agent.error"))
        assert "simulated model outage" in err.output["error"]


class InventingLLM(FakeLLM):
    """Returns ids and codes that are not in the catalogue."""

    def run(self, spec, payload, tools=None):
        res = super().run(spec, payload, tools)
        if spec.name == "classifier":
            res.output.update(
                medicine_id=str(uuid.uuid4()), atc_code="Z99ZZ99", icd11_codes=["NOT-A-CODE"]
            )
        return res


def test_classifier_output_is_checked_against_the_catalogue(run_daily):
    run_daily(llm=InventingLLM())
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(NewsItem).where(NewsItem.medicine_id.is_not(None))
            )
            == 0
        )
        assert (
            db.scalar(
                select(func.count()).select_from(NewsItem).where(NewsItem.atc_code.is_not(None))
            )
            == 0
        )
        assert db.scalar(select(func.count()).select_from(NewsItemIcd)) == 0


@pytest.mark.parametrize(
    "trust,supported,corro,marketing,expected",
    [
        (SourceTrust.official, True, False, False, Confidence.high),
        (SourceTrust.official, False, False, False, Confidence.low),
        (SourceTrust.secondary, True, False, False, Confidence.medium),
        (SourceTrust.secondary, True, True, False, Confidence.high),
        (SourceTrust.marketing, True, True, False, Confidence.low),
        (SourceTrust.official, True, False, True, Confidence.low),
    ],
)
def test_confidence_rules(trust, supported, corro, marketing, expected):
    assert confidence_for(trust, supported, corro, marketing) == expected


def test_gate_rules():
    def item(**kw):
        base = dict(
            is_sponsored=False,
            claim_type=ClaimType.regulatory_fact,
            confidence=Confidence.high,
            summary_plain={"en": "x"},
            headline={"en": "x"},
        )
        return SimpleNamespace(**{**base, **kw})

    assert gate_reasons(item(), False) == []
    assert gate_reasons(item(), True) == [ReviewReason.clinical_change]
    assert gate_reasons(item(is_sponsored=True), False) == [ReviewReason.sponsored]
    assert gate_reasons(item(confidence=Confidence.medium), False) == [ReviewReason.low_confidence]
    assert gate_reasons(item(summary_plain=None), False) == [ReviewReason.low_confidence]


def test_prompts_are_versioned_and_schemas_strict():
    for spec in (
        specs.EXTRACTOR,
        specs.VERIFIER,
        specs.CLASSIFIER,
        specs.SUMMARIZER,
        specs.TREND_ANALYST,
    ):
        assert spec.version.endswith("-v1") and len(spec.system) > 200
        assert spec.schema["additionalProperties"] is False
        assert set(spec.schema["required"]) == set(spec.schema["properties"])
        assert "untrusted" in spec.system or spec is specs.TREND_ANALYST


# --- ClaudeLLM request shape, with a stub client (no network) ---------------------------
class StubMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def _resp(stop, content):
    return SimpleNamespace(
        stop_reason=stop,
        content=content,
        model="claude-opus-5-5",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


def test_claude_llm_runs_tool_loop_with_structured_output():
    tool_use = SimpleNamespace(
        type="tool_use", id="tu_1", name="lookup_medicine", input={"name": "metformin"}
    )
    final = SimpleNamespace(
        type="text",
        text='{"medicine_id": null, "atc_code": null, '
        '"icd11_codes": [], "is_urgent": false, "clinical_change": false, '
        '"rationale": "none"}',
    )
    stub = StubMessages([_resp("tool_use", [tool_use]), _resp("end_turn", [final])])
    llm = ClaudeLLM(client=SimpleNamespace(beta=SimpleNamespace(messages=stub)))
    seen = []
    res = llm.run(
        specs.CLASSIFIER,
        {"event": {"drug_name": "metformin"}},
        lambda name, args: seen.append((name, args)) or {"matches": []},
    )
    assert isinstance(res, LLMResult) and res.output["rationale"] == "none"
    assert seen == [("lookup_medicine", {"name": "metformin"})]
    first = stub.calls[0]
    assert first["model"] == "claude-opus-5-5"
    assert first["thinking"] == {"type": "adaptive"}
    assert first["output_config"]["effort"] == "medium"
    assert first["output_config"]["format"]["type"] == "json_schema"
    assert first["betas"] == [FALLBACK_BETA] and first["fallbacks"] == "default"
    assert all(t["strict"] for t in first["tools"])
    assert "<event>" in first["messages"][0]["content"]
    # second call carries the tool result back
    assert stub.calls[1]["messages"][-1]["content"][0]["type"] == "tool_result"
    assert res.usage == {"input_tokens": 20, "output_tokens": 10}


def test_claude_llm_refusal_raises():
    from app.agents.llm import AgentError

    stub = StubMessages([_resp("refusal", [])])
    llm = ClaudeLLM(client=SimpleNamespace(beta=SimpleNamespace(messages=stub)))
    with pytest.raises(AgentError):
        llm.run(specs.EXTRACTOR, {"source_document": "x"})
