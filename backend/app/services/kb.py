"""Tiny dependency-free retrieval over the policy markdown files (TF-IDF + cosine).

This is the "RAG" retrieval layer. It is deliberately simple so the project runs with no
model downloads. To use embeddings instead (ChromaDB, watsonx.ai, Watson Discovery), implement
the same `search(query, top_k)` signature and swap it in `get_kb()`.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..config import settings

_TOKEN = re.compile(r"[a-z0-9']+")
_STOP = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "is", "are", "was", "be", "it",
    "i", "me", "my", "we", "you", "your", "can", "do", "does", "how", "what", "when", "where",
    "with", "at", "by", "this", "that", "if", "as", "from", "get", "have", "has", "will", "should",
}


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


@dataclass
class Chunk:
    source: str  # e.g. "leave-policy.md#Sick leave"
    title: str
    text: str


@dataclass
class Hit:
    source: str
    text: str
    score: float


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        self._tf = [Counter(tokenize(c.title + " " + c.text)) for c in chunks]
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(chunks)
        self._idf = {t: math.log((n + 1) / (d + 1)) + 1 for t, d in df.items()}
        self._norms = [self._norm(tf) for tf in self._tf]

    def _norm(self, tf: Counter[str]) -> float:
        return math.sqrt(sum((c * self._idf.get(t, 1.0)) ** 2 for t, c in tf.items())) or 1.0

    def search(self, query: str, top_k: int = 3) -> list[Hit]:
        q = Counter(tokenize(query))
        if not q or not self.chunks:
            return []
        qn = self._norm(q)
        hits: list[Hit] = []
        for chunk, tf, norm in zip(self.chunks, self._tf, self._norms):
            dot = sum(c * self._idf.get(t, 1.0) * tf[t] * self._idf.get(t, 1.0) for t, c in q.items() if t in tf)
            score = dot / (qn * norm)
            if score > 0:
                hits.append(Hit(chunk.source, chunk.text, round(score, 4)))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]


def load_chunks(kb_dir: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(kb_dir).glob("*.md")):
        title, section, buf = path.stem, "Overview", []

        def flush() -> None:
            body = "\n".join(buf).strip()
            if body:
                chunks.append(Chunk(f"{path.name}#{section}", f"{title} - {section}", body))

        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
            elif line.startswith("## "):
                flush()
                buf = []
                section = line[3:].strip()
            else:
                buf.append(line)
        flush()
    return chunks


@lru_cache(maxsize=1)
def get_kb() -> KnowledgeBase:
    return KnowledgeBase(load_chunks(settings.kb_dir))


def reload_kb() -> None:
    get_kb.cache_clear()
