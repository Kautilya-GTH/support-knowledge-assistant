from src.retrieve import chunk_text, search, stem, visible_chunks


def test_stemming_matches_word_forms():
    assert stem("approval") == stem("approve") and stem("ownership") == stem("owner")


def test_chunks_keep_whole_sentences_within_limit():
    text = "One sentence here. " * 40
    chunks = chunk_text(text, limit=100)
    assert all(len(c) <= 100 for c in chunks)
    assert all(c.endswith(".") for c in chunks)


def test_permissions_are_applied_before_retrieval(conn):
    sales_docs = {c.doc_id for c in visible_chunks(conn, "sales")}
    assert sales_docs == {"KB-201", "KB-202", "HC-31"}         # no cases, processes or chat
    cs_docs = {c.doc_id for c in visible_chunks(conn, "cs")}
    assert "CASE-4102" in cs_docs and "PROC-11" not in cs_docs
    assert all(h.chunk.source != "cases" for h in search(conn, "CASE-4102 next steps", "sales"))


def test_irrelevant_queries_return_nothing(conn):
    assert search(conn, "refund policy annual plans", "support") == []
