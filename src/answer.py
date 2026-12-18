"""Answer a question from retrieved passages, with citations, or say it isn't there.

The model sees only passages the asker's team may see, tagged [S1], [S2] ... It must cite
them. Citations to tags it wasn't given are removed; an answer left with no valid
citation becomes "not found", so the assistant doesn't answer from thin air.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass

from src.llm import LLM
from src.retrieve import Hit, search, tokens
from src.sync import freshness

NOT_FOUND = ("I couldn't find this in the support sources you can access. "
             "Try rephrasing, or ask in the team channel.")

SYSTEM = (
    "You are an internal support assistant. Answer only from the numbered sources provided. "
    "Cite every sentence with the source tag in square brackets, like [S1]. If the sources "
    "don't answer the question, reply exactly: NOT_FOUND"
)

PROMPT = """Question: {question}

Sources:
{sources}"""

_CITE = re.compile(r"\[(S\d+)\]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Citation:
    tag: str
    doc_id: str
    title: str
    source: str
    updated_at: str


@dataclass(frozen=True)
class Answer:
    text: str
    found: bool
    citations: tuple[Citation, ...]
    warnings: tuple[str, ...]


def build_prompt(question: str, hits: list[Hit]) -> str:
    return PROMPT.format(question=question, sources="\n".join(
        f"[S{i}] ({h.chunk.source} {h.chunk.doc_id}, updated {h.chunk.updated_at}) "
        f"{h.chunk.title} | {h.chunk.text}" for i, h in enumerate(hits, start=1)))


# --- Offline stand-in: extractive answer from the best-matching source sentences ----------
_SRC_LINE = re.compile(r"^\[(S\d+)\] \([^)]*\) [^|]* \| (.+)$", re.M)


def mock_llm(system: str, prompt: str) -> str:
    question = prompt.split("\n", 1)[0].removeprefix("Question: ")
    q = set(tokens(question))
    scored = []
    for m in _SRC_LINE.finditer(prompt):
        for order, sentence in enumerate(_SENTENCE.split(m.group(2))):
            overlap = len(q & set(tokens(sentence)))
            if overlap >= 2:
                scored.append((-overlap, m.group(1), order, sentence.strip()))
    if not scored:
        return "NOT_FOUND"
    picked = sorted(scored)[:3]
    picked.sort(key=lambda s: (int(s[1][1:]), s[2]))          # read in source order
    return " ".join(f"{sentence} [{tag}]" for _, tag, _, sentence in picked)


# --- Validation -----------------------------------------------------------------------------
def finalize(reply: str, hits: list[Hit]) -> tuple[str, tuple[Citation, ...]]:
    tags = {f"S{i}": h.chunk for i, h in enumerate(hits, start=1)}
    reply = reply.strip()
    if not reply or reply.startswith("NOT_FOUND"):
        return NOT_FOUND, ()
    cleaned = _CITE.sub(lambda m: m.group(0) if m.group(1) in tags else "", reply)
    used = [t for t in dict.fromkeys(_CITE.findall(cleaned))]
    if not used:
        return NOT_FOUND, ()
    cites = tuple(Citation(t, tags[t].doc_id, tags[t].title, tags[t].source, tags[t].updated_at)
                  for t in used)
    return re.sub(r"\s{2,}", " ", cleaned).strip(), cites


def ask(conn: sqlite3.Connection, question: str, team: str, llm: LLM, *, now: str,
        k: int = 4) -> Answer:
    hits = search(conn, question, team, k)
    if hits:
        text, cites = finalize(llm.complete(SYSTEM, build_prompt(question, hits)), hits)
    else:
        text, cites = NOT_FOUND, ()
    fresh = freshness(conn, now)
    warnings = tuple(f"{c.source} was last synced {fresh[c.source][0] or 'never'}; "
                     "answer may be out of date"
                     for c in {c.source: c for c in cites}.values() if fresh[c.source][1])
    conn.execute("INSERT INTO questions (asked_at, team, question, found, cited_json, llm) "
                 "VALUES (?, ?, ?, ?, ?, ?)",
                 (now, team, question, int(bool(cites)), json.dumps([c.doc_id for c in cites]),
                  llm.name))
    conn.commit()
    return Answer(text, bool(cites), cites, warnings)
