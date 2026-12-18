"""Scheduled sync from each knowledge source, with freshness tracking.

Sources: support cases, knowledge-base articles, process pages, chat threads and the
public help center. Real connectors would call each system's API; here every source
is read from a JSON snapshot, so changes between syncs can be simulated.

Each document carries an audience: the teams allowed to see it. Case data is limited
to the teams that are allowed to see it, and that filter is applied before retrieval.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SOURCES = ("cases", "kb", "processes", "chat", "help_center")
MAX_AGE_HOURS = 24        # PLACEHOLDER: how old a source may get before answers warn


@dataclass(frozen=True)
class SyncResult:
    source: str
    added: int
    updated: int
    removed: int


def load_snapshot(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    missing = [s for s in SOURCES if s not in data["_visibility"]]
    if missing:
        raise ValueError(f"no visibility rule for sources: {missing}")
    return data


def _hash(doc: dict) -> str:
    return hashlib.sha256(f"{doc['title']}\n{doc['text']}".encode()).hexdigest()[:16]


def sync(conn: sqlite3.Connection, snapshot: dict, now: str,
         sources: tuple[str, ...] = SOURCES) -> list[SyncResult]:
    """Upsert changed documents, remove deleted ones, record the run per source."""
    results = []
    for source in sources:
        audience = json.dumps(sorted(snapshot["_visibility"][source]))
        incoming = {d["id"]: d for d in snapshot.get(source, [])}
        existing = dict(conn.execute(
            "SELECT doc_id, content_hash FROM documents WHERE source = ?", (source,)))
        added = updated = 0
        for doc_id, doc in incoming.items():
            h = _hash(doc)
            if doc_id not in existing:
                added += 1
            elif existing[doc_id] != h:
                updated += 1
            conn.execute(
                "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(doc_id) DO UPDATE SET title = excluded.title, "
                "text = excluded.text, updated_at = excluded.updated_at, "
                "audience_json = excluded.audience_json, content_hash = excluded.content_hash, "
                "synced_at = excluded.synced_at",
                (doc_id, source, doc["title"], doc["text"], doc["updated_at"], audience, h, now))
        removed_ids = set(existing) - set(incoming)
        conn.executemany("DELETE FROM documents WHERE doc_id = ?", [(i,) for i in removed_ids])
        conn.execute("INSERT INTO sync_runs (source, synced_at, added, updated, removed) "
                     "VALUES (?, ?, ?, ?, ?)", (source, now, added, updated, len(removed_ids)))
        results.append(SyncResult(source, added, updated, len(removed_ids)))
    conn.commit()
    return results


def freshness(conn: sqlite3.Connection, now: str,
              max_age_hours: float = MAX_AGE_HOURS) -> dict[str, tuple[str | None, bool]]:
    """{source: (last_synced_at, is_stale)} for every source."""
    out = {}
    current = datetime.fromisoformat(now)
    for source in SOURCES:
        row = conn.execute("SELECT MAX(synced_at) FROM sync_runs WHERE source = ?",
                           (source,)).fetchone()
        last = row[0]
        stale = last is None or (current - datetime.fromisoformat(last)).total_seconds() \
            > max_age_hours * 3600
        out[source] = (last, stale)
    return out
