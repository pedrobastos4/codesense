"""Embeddings. O provedor local não baixa modelo nem envia código para fora."""

from __future__ import annotations

import hashlib
from collections import Counter
from itertools import pairwise
from typing import Protocol

import httpx
import numpy as np

from app.ai.text import query_terms, tokenize
from app.core.errors import AIFailure


class Embedder(Protocol):
    space: str  # vetores só são comparáveis dentro do mesmo espaço

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...
    def embed_query(self, text: str) -> np.ndarray: ...


def _normalize(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return (matrix / np.where(norms == 0, 1, norms)).astype(np.float32)


class LocalEmbedder:
    """Projeção por hashing de termos e pares de termos.

    Captura vocabulário compartilhado, não significado: para equivalência
    semântica de verdade, configure um provedor de embeddings.
    """

    DIMENSIONS = 1024
    space = f"local-hash-v1:{DIMENSIONS}"

    def _vector(self, terms: list[str]) -> np.ndarray:
        vector = np.zeros(self.DIMENSIONS, dtype=np.float32)
        features = Counter(terms)
        features.update(f"{a} {b}" for a, b in pairwise(terms))
        for feature, count in features.items():
            digest = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
            sign = 1.0 if digest & 1 else -1.0
            vector[(digest >> 1) % self.DIMENSIONS] += sign * (1 + np.log(count))
        return vector

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.DIMENSIONS), dtype=np.float32)
        return _normalize(np.stack([self._vector(tokenize(text)) for text in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return _normalize(self._vector(query_terms(text)))


class OpenAICompatibleEmbedder:
    BATCH = 64

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 60,
                 transport: httpx.BaseTransport | None = None) -> None:  # fmt: skip
        self.model = model
        self.space = f"openai_compatible:{model}"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/", headers=headers, timeout=timeout,
            follow_redirects=False, transport=transport,
        )  # fmt: skip

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        rows: list[list[float]] = []
        for start in range(0, len(texts), self.BATCH):
            batch = texts[start : start + self.BATCH]
            try:
                response = self._client.post("embeddings", json={"model": self.model, "input": batch})
                response.raise_for_status()
                data = sorted(response.json()["data"], key=lambda item: item["index"])
                rows += [item["embedding"] for item in data]
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                raise AIFailure("O provedor de embeddings não respondeu como esperado.") from error
        if len(rows) != len(texts):
            raise AIFailure("O provedor de embeddings devolveu uma quantidade inesperada de vetores.")
        return _normalize(np.array(rows, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_documents([text])[0]
