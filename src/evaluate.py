"""Evaluation against a fixed question set.

For each question it checks:
  correct  answerable → cited at least one expected document;
           not answerable → said "not found"
  leak     cited a document the asker's team must not see (must always be 0)
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from src.answer import ask
from src.llm import LLM


@dataclass(frozen=True)
class CaseResult:
    question: str
    team: str
    correct: bool
    leak: bool
    cited: tuple[str, ...]


@dataclass(frozen=True)
class Summary:
    results: tuple[CaseResult, ...]

    @property
    def accuracy(self) -> float:
        return sum(r.correct for r in self.results) / len(self.results)

    @property
    def leaks(self) -> int:
        return sum(r.leak for r in self.results)


def run(conn: sqlite3.Connection, eval_path: Path, llm: LLM, now: str) -> Summary:
    out = []
    for case in json.loads(Path(eval_path).read_text(encoding="utf-8")):
        answer = ask(conn, case["question"], case["team"], llm, now=now)
        cited = tuple(c.doc_id for c in answer.citations)
        if case["answerable"]:
            correct = answer.found and bool(set(cited) & set(case["expect_any"]))
        else:
            correct = not answer.found
        leak = bool(set(cited) & set(case.get("forbidden", [])))
        out.append(CaseResult(case["question"], case["team"], correct and not leak, leak, cited))
    return Summary(tuple(out))
