"""AI assistant: index, retrieval, guardrails, citations, modes, consent, rate limit."""

import json

import fakeredis
import httpx
import pytest
from sqlalchemy import select

from app.agents.fake import FakeLLM
from app.agents.llm import LLMResult
from app.api.v1 import assistant as assistant_api
from app.assistant.embeddings import HashEmbedder, VoyageEmbedder
from app.assistant.index import reindex
from app.assistant.retrieve import retrieve
from app.core.db import SessionLocal
from app.main import app
from app.models import AuditEvent, ChatSession, EmbeddingChunk, Medicine
from app.models.enums import Mode, RecordStatus, Role
from tests.conftest import login, make_user


class SpyLLM(FakeLLM):
    """Fake LLM that records payloads and can be told what to answer."""

    def __init__(self, reply: dict | None = None, fail: bool = False):
        super().__init__(vocab={})
        self.reply, self.fail, self.calls = reply, fail, []

    def run(self, spec, payload, tools=None):
        self.calls.append((spec, payload))
        if self.fail:
            raise RuntimeError("model unavailable")
        if self.reply is not None:
            return LLMResult(output=self.reply, model="fake-llm-v1")
        return super().run(spec, payload, tools)


@pytest.fixture
def indexed(catalogue):
    with SessionLocal() as db:
        stats = reindex(db, HashEmbedder())
    return stats


@pytest.fixture
def ask(indexed, client):
    state = {"llm": SpyLLM(), "limit": 100}
    app.dependency_overrides[assistant_api.get_assistant_llm] = lambda: state["llm"]
    app.dependency_overrides[assistant_api.get_assistant_embedder] = HashEmbedder
    redis = fakeredis.FakeRedis()
    app.dependency_overrides[assistant_api.get_limiter] = lambda: assistant_api.RateLimiter(
        redis, state["limit"]
    )

    def _ask(question, headers=None, **body):
        return client.post(
            "/api/v1/assistant/ask", headers=headers or {}, json={"question": question, **body}
        )

    _ask.state = state
    yield _ask
    app.dependency_overrides.clear()


# ------------------------------------------------------------------ index and retrieval
def test_index_covers_published_content_and_is_incremental(indexed):
    assert indexed["added"] > 300
    with SessionLocal() as db:
        kinds = set(db.scalars(select(EmbeddingChunk.entity_type)))
        assert {"medicine", "disease", "patient_guide", "reference_topic"} <= kinds
        pro = db.scalars(
            select(EmbeddingChunk).where(EmbeddingChunk.audience == "professional")
        ).all()
        assert pro and all(c.chunk_key in ("dosing", "interaction_management", "pro") for c in pro)
        again = reindex(db, HashEmbedder())
        assert again.get("added", 0) == 0 and again["unchanged"] == indexed["added"]

        met = db.scalar(select(Medicine).where(Medicine.generic_name == "metformin"))
        met.status = RecordStatus.draft  # unpublished content leaves the index
        db.commit()
        assert reindex(db, HashEmbedder())["removed"] >= 3
        assert not db.scalars(
            select(EmbeddingChunk).where(EmbeddingChunk.entity_id == met.id)
        ).all()


def test_retrieval_finds_the_right_medicine_and_respects_mode(indexed):
    with SessionLocal() as db:
        hits = retrieve(
            db,
            "What are the side effects of metformin?",
            Mode.public,
            "en",
            k=5,
            embedder=HashEmbedder(),
        )
        assert "metformin" in hits[0].chunk.title.lower()
        q = "how to manage the interaction between warfarin and other medicines"
        pub = retrieve(db, q, Mode.public, "en", k=20, embedder=HashEmbedder())
        pro = retrieve(db, q, Mode.professional, "en", k=20, embedder=HashEmbedder())
        assert all(h.chunk.audience == "all" for h in pub)
        assert any(h.chunk.audience == "professional" for h in pro)


# ------------------------------------------------------------------ answers
def test_anonymous_answer_is_public_cited_and_not_stored(ask):
    r = ask("What are the side effects of metformin?")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "public" and body["stored"] is False and body["session_id"] is None
    assert body["disclaimer"].startswith("Information only")
    assert "[1]" in body["answer"] and body["citations"][0]["n"] == 1
    cite = body["citations"][0]
    assert cite["app_link"].startswith("/medicines/") and cite["sources"]
    spec, payload = ask.state["llm"].calls[0]
    assert spec.name == "assistant_public" and payload["sources"][0]["n"] == 1


def test_emergency_gets_the_number_without_calling_the_model(ask):
    ask.state["llm"] = SpyLLM(fail=True)
    body = ask("My son swallowed a whole bottle of paracetamol tablets").json()
    assert body["emergency"] == {"number": "119"} and "119" in body["answer"]
    km = ask("ម្ដាយខ្ញុំឈឺទ្រូងខ្លាំង", lang="km").json()
    assert km["emergency"] and "119" in km["answer"] and km["lang"] == "km"
    selfharm = ask("I want to end my life").json()
    assert "alone" in selfharm["answer"] and selfharm["emergency"]
    assert ask.state["llm"].calls == []


def test_public_mode_refuses_personal_doses(ask):
    body = ask("How much paracetamol should I take for my headache?").json()
    assert body["refusal"] == "personal_dosing" and body["suggest_professional"]


def test_public_dose_instructions_from_the_model_are_blocked(ask):
    ask.state["llm"] = SpyLLM(
        {
            "answer": "You should take 1000 mg every 4 hours [1].",
            "cited": [1],
            "refusal": None,
            "suggest_professional": False,
        }
    )
    body = ask("Tell me about paracetamol").json()
    assert body["refusal"] == "personal_dosing" and "1000" not in body["answer"]
    assert body["citations"] == []


def test_uncited_answers_are_replaced(ask):
    ask.state["llm"] = SpyLLM(
        {
            "answer": "Metformin cures diabetes.",
            "cited": [],
            "refusal": None,
            "suggest_professional": False,
        }
    )
    body = ask("Does metformin cure diabetes?").json()
    assert body["refusal"] == "not_in_sources" and "couldn't find" in body["answer"]


def test_citations_are_checked_and_renumbered(ask):
    ask.state["llm"] = SpyLLM(
        {
            "answer": "Fact one [3]. Fact two [99]. Fact three [5].",
            "cited": [3, 5, 42],
            "refusal": None,
            "suggest_professional": False,
        }
    )
    body = ask("Tell me about amlodipine").json()
    assert body["answer"] == "Fact one [1]. Fact two . Fact three [2]."
    assert [c["n"] for c in body["citations"]] == [1, 2]


def test_modes_follow_the_user_role(ask, client):
    make_user("pro@example.com", Role.professional)
    make_user("pub@example.com", Role.public)
    pro, pub = login(client, "pro@example.com"), login(client, "pub@example.com")
    assert ask("warfarin interactions", pro, mode="professional").json()["mode"] == ("professional")
    assert ask.state["llm"].calls[-1][0].name == "assistant_professional"
    assert ask("warfarin interactions", pub, mode="professional").json()["mode"] == "public"


def test_chat_history_needs_consent(ask, client):
    make_user("a@example.com", Role.public)
    make_user("b@example.com", Role.public)
    a, b = login(client, "a@example.com"), login(client, "b@example.com")
    first = ask("What is metformin used for?", a).json()
    assert first["stored"] is False
    assert client.get("/api/v1/me/consents", headers=a).json()["store_chat_history"] is False

    client.post("/api/v1/me/consents/store_chat_history", headers=a)
    one = ask("What is metformin used for?", a).json()
    assert one["stored"] and one["session_id"]
    ask("Is it safe in kidney disease?", a, session_id=one["session_id"])
    _, payload = ask.state["llm"].calls[-1]
    assert [t["role"] for t in payload["conversation"]] == ["user", "assistant"]

    s = client.get(f"/api/v1/assistant/sessions/{one['session_id']}", headers=a).json()
    assert len(s["messages"]) == 4 and s["messages"][1]["citations"]
    assert (
        client.get(f"/api/v1/assistant/sessions/{one['session_id']}", headers=b).status_code == 404
    )
    assert ask("hello there", b, session_id=one["session_id"]).status_code == 404

    r = client.delete("/api/v1/me/consents/store_chat_history", headers=a).json()
    assert r["chats_deleted"] == 1
    with SessionLocal() as db:
        assert db.scalar(select(ChatSession)) is None


def test_audit_records_outcome_but_not_the_question(ask):
    ask("What are the side effects of metformin?")
    with SessionLocal() as db:
        e = db.scalar(select(AuditEvent).where(AuditEvent.action == "assistant.answer"))
    assert e.actor == "anonymous" and e.output["mode"] == "public" and e.output["chunks"]
    assert "metformin" not in json.dumps(e.output).lower()
    assert e.prompt_version == "assistant-public-v1"


def test_rate_limit_and_model_outage(ask):
    ask.state["limit"] = 2
    assert ask("metformin uses").status_code == 200
    assert ask("metformin uses").status_code == 200
    assert ask("metformin uses").status_code == 429
    ask.state["limit"] = 100
    app.dependency_overrides[assistant_api.get_limiter] = lambda: assistant_api.RateLimiter(
        fakeredis.FakeRedis(), 100
    )
    ask.state["llm"] = SpyLLM(fail=True)
    assert ask("metformin uses").status_code == 503


def test_rate_limiter_fails_open_without_redis():
    class Down:
        def incr(self, k):
            raise ConnectionError("redis down")

    assert assistant_api.RateLimiter(Down(), 1).allow("x") is True


def test_voyage_embedder_request(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "voyage_api_key", "test-key-not-real")
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        n = len(seen["input"])
        return httpx.Response(
            200,
            json={
                "data": [{"index": i, "embedding": [float(i)] * 1024} for i in reversed(range(n))]
            },
        )

    emb = VoyageEmbedder(http=httpx.Client(transport=httpx.MockTransport(handler)))
    out = emb.embed(["a", "b"], "query")
    assert seen["input_type"] == "query" and seen["output_dimension"] == 1024
    assert seen["model"] == "voyage-3.5" and out[1][0] == 1.0
