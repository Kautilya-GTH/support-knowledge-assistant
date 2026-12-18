from src import evaluate
from src.cli import main
from tests.conftest import EVAL, MOCK, NOW


def test_eval_set_passes_with_no_leaks(conn):
    summary = evaluate.run(conn, EVAL, MOCK, NOW)
    assert summary.leaks == 0
    assert summary.accuracy == 1.0


def test_cli_flow(tmp_path, capsys):
    db = str(tmp_path / "kb.sqlite")
    assert main(["sync", "--db", db, "--now", "2026-07-16T09:00"]) == 0
    assert main(["ask", "--db", db, "--team", "sales", "--now", "2026-07-16T10:00",
                 "What does error E-417 mean?"]) == 0
    assert "KB-201" in capsys.readouterr().out
    assert main(["sources", "--db", db, "--now", "2026-07-18T10:00"]) == 0
    assert "STALE" in capsys.readouterr().out
    assert main(["eval", "--db", db, "--now", "2026-07-16T10:00"]) == 0
    assert "permission leaks 0" in capsys.readouterr().out
