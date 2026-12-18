import pytest

from src.answer import NOT_FOUND, ask, finalize
from src.llm import LLM
from src.retrieve import search
from tests.conftest import MOCK, NOW


def test_answer_cites_sources_with_dates(conn):
    ans = ask(conn, "Do I need an account admin to approve an account ownership change?",
              "support", MOCK, now=NOW)
    assert ans.found and "account admin" in ans.text
    assert {c.doc_id for c in ans.citations} >= {"KB-202"}
    assert all(c.updated_at for c in ans.citations) and ans.warnings == ()


def test_not_found_instead_of_guessing(conn):
    ans = ask(conn, "What is the refund policy for annual plans?", "support", MOCK, now=NOW)
    assert (ans.text, ans.found, ans.citations) == (NOT_FOUND, False, ())


def test_invented_citations_removed_and_uncited_answers_rejected(conn):
    hits = search(conn, "What does error E-417 mean?", "support")
    text, cites = finalize("It is a token problem [S1]. Also see [S9].", hits)
    assert "[S9]" not in text and [c.tag for c in cites] == ["S1"]
    assert finalize("Confident answer with no sources.", hits) == (NOT_FOUND, ())
    assert finalize("NOT_FOUND", hits) == (NOT_FOUND, ())


def test_model_cannot_cite_what_the_team_cannot_see(conn):
    def sneaky(system, prompt):
        return "See the case notes [S1] and [S7]."
    ans = ask(conn, "What does error E-417 mean?", "sales", LLM("sneaky", sneaky), now=NOW)
    assert all(c.source != "cases" for c in ans.citations)


def test_stale_sources_produce_warnings(conn):
    ans = ask(conn, "What does error E-417 mean?", "support", MOCK, now="2026-07-20T10:00:00")
    assert ans.found and any("answer may be out of date" in w for w in ans.warnings)


@pytest.mark.parametrize("team", ["support", "cs", "sales"])
def test_questions_are_logged(conn, team):
    ask(conn, "What does error E-417 mean?", team, MOCK, now=NOW)
    assert conn.execute("SELECT team FROM questions").fetchone() == (team,)
