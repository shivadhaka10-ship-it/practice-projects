# Document Q&A (RAG) over a small docs set

A retrieval-augmented question-answering system over a set of product
documentation pages. Ask a natural-language question; it finds the relevant
passages and answers from them — and says "I couldn't find it" when the answer
isn't in the docs, instead of making something up.

This is the kind of small, self-contained job a client posts as *"build a bot
that answers questions from our help docs"*. It is built to be read and
explained, not just run.

## What it does

1. **Ingest & chunk** — loads the Markdown docs in `data/docs/` and splits each
   into paragraph-sized chunks, keeping a list together with its lead-in line.
2. **Retrieve** — ranks chunks against the question with a TF-IDF + cosine
   index and returns the top *k*.
3. **Answer** — extracts the best-matching sentence(s) from the retrieved
   chunks. Optionally sends the retrieved context to the Claude API for a
   fluent answer (see below).
4. **Abstain** — if the question's informative terms aren't well covered by the
   retrieved chunks, it declines to answer. For a docs bot this matters more
   than fluency: a wrong confident answer is worse than "not in the docs".

## Running it

Tested on **Python 3.12** — no third-party packages for the default
pipeline. From this directory:

```bash
# one-shot
python -m src.rag "what is the rate limit on the business plan?"

# interactive
python -m src.rag

# run the evaluation
python -m src.evaluate
python -m src.evaluate --sweep        # sweep the abstain threshold
```

## Results

Measured against 18 hand-labelled questions in `data/eval.json` (16 answerable
across all 8 docs, 2 deliberately out-of-scope):

| Metric | Result |
|---|---|
| Retrieval recall@4 (gold doc in top-4) | **100%** (16/16) |
| Answerable questions answered correctly | **94%** (15/16) |
| Out-of-scope questions correctly declined | **100%** (2/2) |
| **Overall** | **94%** (17/18) |

### Error analysis — the one miss

*"What is the minimum password length?"* is answered in the docs ("at least 10
characters") but the system abstains. The question's words — *minimum*,
*length* — never appear in the docs, so a purely lexical (TF-IDF) retriever
can't bridge the gap. Note it **abstains rather than answering wrongly**, which
is the safe failure for a docs bot.

This is the textbook limitation of keyword retrieval and the reason to reach
for dense embeddings next (see below) — a sentence-embedding retriever matches
*minimum length* to *at least 10 characters* by meaning, not by shared words.

### Why the abstain threshold is 0.50

`evaluate.py --sweep` scores every threshold. Coverage of the two out-of-scope
questions is 0.12 and 0.23, while every answerable question except the one
above sits at 0.59+ — a clean gap, so any threshold from 0.30 to 0.55 is
optimal. 0.50 sits in the middle of that band.

## Using the Claude API (optional)

The retrieve-and-abstain logic is unchanged; only the wording of the answer
changes. The results above are for the default mode. This mode has not been
tested against the live API.

```bash
export ANTHROPIC_API_KEY=sk-ant-...        # Windows: setx ANTHROPIC_API_KEY ...
python -m src.rag --llm "how do I verify a webhook signature?"
```

The model is told to answer **only** from the retrieved context and to abstain
otherwise, so retrieval quality still bounds correctness. No SDK is needed —
the call uses the standard library.

## Using it on real documents

Drop your own `.md` files into `data/docs/` (the filename becomes the source
id) and re-run. To measure quality on your own content, add questions to
`data/eval.json` in the same shape.

## Layout

```
data/docs/        the document set (one Markdown file per source)
data/eval.json    hand-labelled questions with gold answers
src/tfidf.py       TF-IDF vectoriser + cosine similarity (no deps)
src/corpus.py      load and chunk the docs
src/retriever.py   top-k retrieval + query-coverage signal
src/generate.py    extractive answer, optional Claude answer, abstain logic
src/rag.py         command-line / interactive Q&A
src/evaluate.py    the evaluation harness
```

## Honest limitations

- TF-IDF retrieval is lexical; it misses paraphrases (see the error analysis).
  The planned next step is an embeddings retriever behind the same interface.
- The corpus here is a small sample built for the demo; numbers scale with
  corpus size and chunking choices, which is why the eval harness is included.
