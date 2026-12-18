"""Chunking and BM25 retrieval over the documents a team is allowed to see.

Pure Python, no vector database: enough to show the pattern and keep tests exact.
Permission filtering happens BEFORE scoring, so restricted text can never be retrieved.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass

CHUNK_CHARS = 400
K1, B = 1.5, 0.75
MIN_SCORE = 1.0           # below this, a passage doesn't count as relevant

_TOKEN = re.compile(r"[a-z0-9]+")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
STOPWORDS = frozenset(
    "a an and are as at be by can do does for from how i if in is it its me my no not of on "
    "or our the their then this to was we what when where which who why will with you your "
    "should there any".split())


_SUFFIXES = ("ship", "ation", "ing", "al", "ed", "es", "e", "s")


def stem(word: str) -> str:
    """Tiny suffix stripper so approve/approval and owner/ownership match."""
    for suffix in _SUFFIXES:
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS]


@dataclass(frozen=True)
class Chunk:
    doc_id: str
    source: str
    title: str
    updated_at: str
    text: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def chunk_text(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    """Group whole sentences into chunks of at most `limit` characters."""
    chunks, current = [], ""
    for sentence in _SENTENCE.split(text.strip()):
        if current and len(current) + 1 + len(sentence) > limit:
            chunks.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current)
    return chunks


def visible_chunks(conn: sqlite3.Connection, team: str) -> list[Chunk]:
    out = []
    for doc_id, source, title, text, updated, audience in conn.execute(
            "SELECT doc_id, source, title, text, updated_at, audience_json FROM documents "
            "ORDER BY doc_id"):
        if team not in json.loads(audience):
            continue
        out += [Chunk(doc_id, source, title, updated, c) for c in chunk_text(text)]
    return out


def search(conn: sqlite3.Connection, query: str, team: str, k: int = 4) -> list[Hit]:
    chunks = visible_chunks(conn, team)
    if not chunks:
        return []
    docs = [tokens(f"{c.title} {c.text}") for c in chunks]
    avg_len = sum(len(d) for d in docs) / len(docs)
    df = Counter(t for d in docs for t in set(d))
    n = len(docs)
    q = set(tokens(query))
    hits = []
    for chunk, words in zip(chunks, docs, strict=True):
        tf = Counter(words)
        score = 0.0
        for term in q:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            score += idf * tf[term] * (K1 + 1) / (
                tf[term] + K1 * (1 - B + B * len(words) / avg_len))
        if score >= MIN_SCORE:
            hits.append(Hit(chunk, score))
    hits.sort(key=lambda h: (-h.score, h.chunk.doc_id))
    return hits[:k]
