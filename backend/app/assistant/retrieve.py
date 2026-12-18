"""Hybrid retrieval: vector similarity plus trigram keyword match, fused by rank."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.assistant.embeddings import Embedder, get_embedder
from app.models import EmbeddingChunk
from app.models.enums import Mode

RRF_K = 60


@dataclass
class Hit:
    chunk: EmbeddingChunk
    score: float


def retrieve(
    db: Session, question: str, mode: Mode, lang: str, k: int = 8, embedder: Embedder | None = None
) -> list[Hit]:
    embedder = embedder or get_embedder()
    langs = ["en"] if lang == "en" else [lang, "en"]
    base = select(EmbeddingChunk).where(EmbeddingChunk.lang.in_(langs))
    if mode == Mode.public:
        base = base.where(EmbeddingChunk.audience == "all")
    qvec = embedder.embed([question], "query")[0]
    vec_rows = db.scalars(
        base.order_by(EmbeddingChunk.embedding.cosine_distance(qvec)).limit(k * 3)
    ).all()
    sim = func.word_similarity(
        question.lower(), func.lower(EmbeddingChunk.title + " " + EmbeddingChunk.content)
    )
    kw_rows = db.scalars(base.where(sim > 0.2).order_by(sim.desc()).limit(k * 3)).all()
    scores: dict = {}
    rows: dict = {}
    for ranked in (vec_rows, kw_rows):
        for rank, c in enumerate(ranked):
            scores[c.id] = scores.get(c.id, 0.0) + 1.0 / (RRF_K + rank + 1)
            rows[c.id] = c
    best = sorted(scores, key=scores.get, reverse=True)[:k]
    return [Hit(rows[i], scores[i]) for i in best]
