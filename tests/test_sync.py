import copy
import json

from src import sync
from tests.conftest import SNAPSHOT, SYNCED


def test_first_sync_adds_everything(conn):
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 9


def test_resync_detects_updates_and_deletions(conn):
    snap = copy.deepcopy(json.loads(SNAPSHOT.read_text()))
    snap["cases"][1]["text"] += " Update: fixed by re-authorizing."
    snap["kb"] = snap["kb"][:1]
    results = {r.source: r for r in sync.sync(conn, snap, "2026-07-17T09:00:00")}
    assert (results["cases"].added, results["cases"].updated) == (0, 1)
    assert results["kb"].removed == 1
    assert conn.execute("SELECT 1 FROM documents WHERE doc_id='KB-202'").fetchone() is None


def test_freshness_flags_old_and_never_synced_sources(conn):
    fresh = sync.freshness(conn, "2026-07-16T20:00:00")
    assert fresh["kb"] == (SYNCED, False)
    assert sync.freshness(conn, "2026-07-18T09:00:01")["kb"][1] is True


def test_partial_sync_only_touches_named_sources(conn):
    sync.sync(conn, sync.load_snapshot(SNAPSHOT), "2026-07-20T09:00:00", sources=("cases",))
    fresh = sync.freshness(conn, "2026-07-20T10:00:00")
    assert fresh["cases"][1] is False and fresh["kb"][1] is True
