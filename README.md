# Support knowledge assistant

**An internal assistant that answers support questions from cases, knowledge-base articles, process docs, chat threads and the help center, cites its sources, and only uses what the asker's team is allowed to see.**

Support reps, CSMs and AEs, especially new hires, lose time hunting for procedures and case history across five places. This assistant syncs those sources on a schedule, retrieves the passages that matter, and answers with a citation on every sentence. When the sources don't cover a question, it says so instead of guessing.

> **About this repo.** I designed and built this assistant. This repo is a public reference implementation of the pattern. It runs on **synthetic data only** and contains no employer code, cases, articles, internal processes or chat history. It makes no claims about production use or accuracy beyond the small synthetic evaluation set included here.

## How it works

```
 sources (scheduled sync)                    per source: added · updated · removed, last-synced time
   support cases ───────┐  visible to: support, cs
   knowledge base ──────┤  visible to: support, cs, sales
   process docs ────────┼► documents  visible to: support
   chat threads ────────┤  visible to: support
   help center ─────────┘  visible to: support, cs, sales
                              │
 question + team ─────────────▼
   1. filter      keep only documents the team may see   (before any scoring)
   2. retrieve    sentence-aware chunks · BM25 · minimum relevance score
   3. answer      LLM sees tagged passages [S1] [S2] …, must cite each sentence
   4. check       citations to tags it wasn't given are removed;
                  no valid citation left → "not found", never an unsupported answer
   5. warn        a cited source past its freshness window → "may be out of date"
```

| Piece | In the real setup | In this repo |
|---|---|---|
| Cases and KB articles | Service Cloud | `cases` and `kb` in `fixtures/sources/all.json` |
| Process docs | Confluence | `processes` |
| Chat knowledge | Slack | `chat` |
| Public docs | Help Center | `help_center` |
| Assistant | Custom GPT or equivalent bot | BM25 retrieval + pluggable LLM (offline mock by default) |

The visibility rules (`_visibility` in the snapshot) are placeholders. In practice they come from each system's own permissions.

## Guardrails

- **Permissions before retrieval.** A team never retrieves text it isn't allowed to see, so the model can't leak it.
- **Cite or say nothing.** Every answer must cite the passages it used; invented citations are stripped, and uncited answers become "not found".
- **Freshness.** Each source records when it was last synced; answers warn when a cited source is older than `MAX_AGE_HOURS`.
- **Question log.** Every question, team, outcome and cited document is logged for review and tuning.

## Evaluation

`fixtures/eval.json` holds eight synthetic questions. Each one checks a correct answer, or a correct "not found" for unanswerable questions and for questions the team isn't allowed to see. It also checks that no forbidden document is cited. `eval` exits non-zero if anything leaks.

```
ok   [support] Do I need an account admin to approve an account ownership change?  -> ['KB-202', 'CASE-4101', 'HC-31']
ok   [sales  ] What does error E-417 mean?  -> ['KB-201']
ok   [sales  ] What are the next steps on case CASE-4102?  -> not found
ok   [support] What is the refund policy for annual plans?  -> not found
ok   [cs     ] When should I escalate a case to Tier 2?  -> ['CASE-4102']
...
accuracy 100%  ·  permission leaks 0
```

Eight questions only show that the pipeline works. A real rollout would need a much larger question set drawn from real rep questions.

## Quick start

```bash
pip install -e ".[dev]"

python -m src.cli sync --now 2026-07-16T09:00
python -m src.cli ask --team support --now 2026-07-16T10:00 \
    "Do I need an account admin to approve an account ownership change?"
python -m src.cli ask --team sales "What are the next steps on case CASE-4102?"   # not found
python -m src.cli sources --now 2026-07-18T10:00                                  # STALE flags
python -m src.cli eval --now 2026-07-16T10:00

ruff check . && pytest -q
```

### Example (synthetic)

```
Changing the account owner needs approval from an account admin. [S1] Ownership changes require
approval from an existing account admin. [S2] Account admins can add or remove users, change
billing contacts, and approve ownership changes. [S3]
  [S1] KB-202 · Who can approve account ownership changes · kb, updated 2026-04-02
  [S2] CASE-4101 · Customer cannot change account owner · cases, updated 2026-07-01
  [S3] HC-31 · Managing account admins · help_center, updated 2026-01-20
```

## Using a real model

The default `mock` model builds an extractive answer from the best-matching source sentences, so everything runs offline and deterministically. To use a real model:

```bash
export LLM_PROVIDER=anthropic   LLM_MODEL=<model id>   ANTHROPIC_API_KEY=...
# or LLM_PROVIDER=openai (OPENAI_API_KEY) · or LLM_PROVIDER=cortex (pip install -e ".[cortex]")
python -m src.cli ask --team support "When should I escalate a case to Tier 2?"
```

Permission filtering, citation checks and freshness warnings apply to every provider.

## Project layout

```
fixtures/sources/all.json   synthetic cases, KB articles, process docs, chat and help center
fixtures/eval.json          evaluation questions with expected and forbidden documents
src/sync.py                 scheduled sync, change detection, freshness
src/retrieve.py             permission filter, chunking, stemming, BM25
src/answer.py               prompt, offline extractive model, citation checks, warnings
src/evaluate.py             accuracy and leak checks
src/llm.py                  pluggable providers: mock, anthropic, openai, cortex
src/cli.py                  sync · ask · sources · eval
```

## Tests

22 tests cover sync (adds, updates, deletions, partial syncs, freshness), chunking and stemming, permission filtering, irrelevant queries, cited answers, "not found" instead of guessing, removal of invented citations, a model that tries to cite hidden passages, stale-source warnings, the question log and the full evaluation set.

## License

MIT. See [LICENSE](LICENSE).
