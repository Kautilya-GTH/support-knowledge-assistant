"""Command line.

    python -m src.cli sync    --db out/kb.sqlite [--now 2026-07-16T09:00]
    python -m src.cli ask     --db out/kb.sqlite --team support "What does error E-417 mean?"
    python -m src.cli sources --db out/kb.sqlite
    python -m src.cli eval    --db out/kb.sqlite
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from src import evaluate, store, sync
from src.answer import ask, mock_llm
from src.llm import PROVIDERS, get_llm

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "fixtures" / "sources" / "all.json"
EVAL = ROOT / "fixtures" / "eval.json"
TEAMS = ("support", "cs", "sales")


def _now() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kb", description="Support knowledge assistant")
    sub = p.add_subparsers(dest="cmd", required=True)
    db_default = Path("out/kb.sqlite")
    s = sub.add_parser("sync", help="pull every source (run on a schedule)")
    s.add_argument("--db", type=Path, default=db_default)
    s.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    s.add_argument("--now", default=None)
    a = sub.add_parser("ask", help="ask a question as a member of a team")
    a.add_argument("--db", type=Path, default=db_default)
    a.add_argument("--team", choices=TEAMS, required=True)
    a.add_argument("--now", default=None)
    a.add_argument("--llm", choices=PROVIDERS, default=None)
    a.add_argument("question")
    so = sub.add_parser("sources", help="document counts and freshness per source")
    so.add_argument("--db", type=Path, default=db_default)
    so.add_argument("--now", default=None)
    e = sub.add_parser("eval", help="run the evaluation question set")
    e.add_argument("--db", type=Path, default=db_default)
    e.add_argument("--eval", type=Path, default=EVAL)
    e.add_argument("--now", default=None)
    e.add_argument("--llm", choices=PROVIDERS, default=None)
    args = p.parse_args(argv)
    now = args.now or _now()

    conn = store.connect(args.db)
    try:
        if args.cmd == "sync":
            for r in sync.sync(conn, sync.load_snapshot(args.snapshot), now):
                print(f"{r.source:12} +{r.added} ~{r.updated} -{r.removed}")
        elif args.cmd == "ask":
            ans = ask(conn, args.question, args.team, get_llm(args.llm, mock_llm), now=now)
            print(ans.text)
            for c in ans.citations:
                print(f"  [{c.tag}] {c.doc_id} · {c.title} · {c.source}, updated {c.updated_at}")
            for w in ans.warnings:
                print(f"  ! {w}")
        elif args.cmd == "sources":
            counts = dict(conn.execute("SELECT source, COUNT(*) FROM documents GROUP BY source"))
            for source, (last, stale) in sync.freshness(conn, now).items():
                print(f"{source:12} {counts.get(source, 0):3} docs  last sync {last or 'never'}"
                      f"{'  STALE' if stale else ''}")
        elif args.cmd == "eval":
            summary = evaluate.run(conn, args.eval, get_llm(args.llm, mock_llm), now)
            for r in summary.results:
                mark = "ok  " if r.correct else "FAIL"
                print(f"{mark} [{r.team:7}] {r.question}  -> {list(r.cited) or 'not found'}"
                      f"{'  LEAK' if r.leak else ''}")
            print(f"accuracy {summary.accuracy:.0%}  ·  permission leaks {summary.leaks}")
            return 0 if summary.leaks == 0 else 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
