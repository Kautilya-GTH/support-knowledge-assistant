from pathlib import Path

import pytest

from src import store, sync
from src.answer import mock_llm
from src.llm import LLM

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = ROOT / "fixtures" / "sources" / "all.json"
EVAL = ROOT / "fixtures" / "eval.json"
MOCK = LLM("mock", mock_llm)
SYNCED = "2026-07-16T09:00:00"
NOW = "2026-07-16T10:00:00"


@pytest.fixture
def conn():
    c = store.connect(":memory:")
    sync.sync(c, sync.load_snapshot(SNAPSHOT), SYNCED)
    yield c
    c.close()
