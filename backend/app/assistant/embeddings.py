"""Text embeddings for the knowledge index (1024 dimensions, cosine distance)."""

import hashlib
import math
import re
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.models.catalog import EMBEDDING_DIMS

TOKEN = re.compile(r"[\w\u1780-\u17ff]+", re.UNICODE)


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        """kind is "document" when indexing and "query" when searching."""
        ...


class HashEmbedder:
    """Deterministic feature hashing of words and word pairs. No network, no model.
    Good enough to find documents that share words with the question."""

    name = "hash-v1"

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * EMBEDDING_DIMS
        words = [w.lower() for w in TOKEN.findall(text)]
        feats = words + [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]
        for f in feats:
            h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "big")
            vec[h % EMBEDDING_DIMS] += 1.0 if (h >> 63) & 1 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class VoyageEmbedder:
    """Voyage AI embeddings API."""

    def __init__(self, http: httpx.Client | None = None) -> None:
        s = get_settings()
        if not s.voyage_api_key:
            raise RuntimeError("MEDIGUIDE_VOYAGE_API_KEY is not set")
        self.name = s.voyage_model
        self.url = s.voyage_url
        self.http = http or httpx.Client(
            timeout=30, headers={"Authorization": f"Bearer {s.voyage_api_key}"}
        )

    def embed(self, texts: list[str], kind: str) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = self.http.post(
                self.url,
                json={
                    "input": texts[i : i + 64],
                    "model": self.name,
                    "input_type": kind,
                    "output_dimension": EMBEDDING_DIMS,
                },
            )
            r.raise_for_status()
            rows = sorted(r.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in rows)
        return out


def get_embedder() -> Embedder:
    return VoyageEmbedder() if get_settings().embedding_provider == "voyage" else HashEmbedder()
