"""Busca híbrida: BM25 (termos exatos) e cosseno (embeddings), unidos por posição."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

import numpy as np

from app.ai.embeddings import Embedder
from app.ai.text import query_terms, tokenize
from app.analyzers.languages import is_test_path
from app.models import CodeChunk

MIN_SEMANTIC = 0.35
K1, B, RRF = 1.4, 0.7, 60


@dataclass(frozen=True)
class Hit:
    chunk: CodeChunk
    score: float


def _bm25(documents: list[list[str]], terms: list[str]) -> np.ndarray:
    scores = np.zeros(len(documents))
    lengths = np.array([len(d) for d in documents], dtype=float)
    average = lengths.mean() or 1.0
    counts = [Counter(d) for d in documents]
    for position, term in enumerate(terms):
        frequency = np.array([c[term] for c in counts], dtype=float)
        matching = int((frequency > 0).sum())
        if not matching:
            continue
        rarity = math.log(1 + (len(documents) - matching + 0.5) / (matching + 0.5))
        # Os primeiros termos são os da pergunta; sinônimos vêm depois e pesam menos.
        weight = 1.0 if position < 8 else 0.6
        scores += weight * rarity * frequency * (K1 + 1) / (frequency + K1 * (1 - B + B * lengths / average))
    return scores


def search(chunks: list[CodeChunk], question: str, embedder: Embedder | None, limit: int = 8) -> list[Hit]:
    """Lista vazia significa que nada no índice sustenta a pergunta."""
    terms = query_terms(question)
    if not chunks or not terms:
        return []
    # Caminho e símbolo repetidos: quem pergunta por "auth" quer auth.py primeiro.
    documents = [tokenize(f"{c.path} {c.path} {c.symbol} {c.symbol} {c.symbol} {c.content}") for c in chunks]
    lexical = _bm25(documents, terms)
    semantic = np.zeros(len(chunks))
    if embedder is not None:
        matrix = np.frombuffer(b"".join(c.embedding for c in chunks), dtype=np.float32).reshape(len(chunks), -1)
        semantic = matrix @ embedder.embed_query(question)
    relevant = (lexical > 0) | (semantic >= MIN_SEMANTIC)
    fused = np.zeros(len(chunks))
    for scores in (lexical, semantic):
        for rank, index in enumerate(np.argsort(-scores, kind="stable")):
            if scores[index] > 0:
                fused[index] += 1 / (RRF + rank)
    # Testes repetem o vocabulário do código que exercitam e encobririam a implementação.
    about_tests = "test" in terms
    for index, chunk in enumerate(chunks):
        if chunk.kind == "document":
            fused[index] *= 0.8
        elif not about_tests and is_test_path(chunk.path):
            fused[index] *= 0.7
    order = [int(i) for i in np.argsort(-fused, kind="stable") if relevant[i]]
    hits: list[Hit] = []
    per_file: Counter[str] = Counter()
    for index in order:
        if per_file[chunks[index].path] < 3:
            per_file[chunks[index].path] += 1
            hits.append(Hit(chunks[index], float(fused[index])))
        if len(hits) == limit:
            break
    return hits
