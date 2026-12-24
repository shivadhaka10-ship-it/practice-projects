"""Evaluate the RAG pipeline against the hand-labelled set in data/eval.json.

    python -m src.evaluate            # metrics at the default threshold
    python -m src.evaluate --sweep    # also sweep the abstain threshold

Metrics reported:
  * Retrieval recall@k  - did the gold document appear in the top-k chunks?
  * Answer accuracy     - for answerable questions, did the answer contain the
                          expected fact (and not wrongly abstain)?
  * Abstention accuracy - for unanswerable questions, did it correctly abstain?
Run from the rag-doc-qa/ directory.
"""

import argparse
import json
import os

from .generate import extractive_answer
from .retriever import Retriever

_HERE = os.path.dirname(os.path.abspath(__file__))
EVAL_PATH = os.path.join(_HERE, "..", "data", "eval.json")


def _load_eval():
    with open(EVAL_PATH, encoding="utf-8") as fh:
        return json.load(fh)["questions"]


def _keyword_hit(answer_text, keywords):
    low = answer_text.lower()
    return any(kw.lower() in low for kw in keywords)


def _score_question(retriever, item, k):
    retrieved = retriever.retrieve(item["q"], k=k)
    sources = [c["doc_id"] for _, c in retrieved]
    return {
        "item": item,
        "sources": sources,
        "top_score": retrieved[0][0] if retrieved else 0.0,
        "coverage": retriever.coverage(item["q"], retrieved),
        "answer": extractive_answer(item["q"], retrieved),
        "retrieval_hit": (item["gold_doc"] in sources) if item["answerable"] else None,
    }


def _evaluate_at(rows, min_coverage):
    ans_total = ans_correct = un_total = un_correct = 0
    for r in rows:
        item = r["item"]
        abstained = r["top_score"] <= 0.0 or r["coverage"] < min_coverage
        if item["answerable"]:
            ans_total += 1
            if not abstained and _keyword_hit(r["answer"], item["gold_keywords"]):
                ans_correct += 1
        else:
            un_total += 1
            if abstained:
                un_correct += 1
    return ans_correct, ans_total, un_correct, un_total


def main(argv=None):
    parser = argparse.ArgumentParser(description="Evaluate the Meridian RAG pipeline.")
    parser.add_argument("-k", type=int, default=4, help="chunks retrieved per query")
    parser.add_argument("--min-coverage", type=float, default=0.50,
                        help="abstain below this idf-weighted query coverage")
    parser.add_argument("--sweep", action="store_true",
                        help="sweep the abstain threshold and print a table")
    args = parser.parse_args(argv)

    retriever = Retriever()
    rows = [_score_question(retriever, item, args.k) for item in _load_eval()]

    # Retrieval recall@k over answerable questions.
    ans_rows = [r for r in rows if r["item"]["answerable"]]
    recall = sum(1 for r in ans_rows if r["retrieval_hit"]) / len(ans_rows)

    print(f"Corpus: {len(retriever.chunks)} chunks from "
          f"{len(set(c['doc_id'] for c in retriever.chunks))} documents")
    print(f"Questions: {len(rows)} ({len(ans_rows)} answerable, "
          f"{len(rows) - len(ans_rows)} unanswerable)\n")

    print(f"Retrieval recall@{args.k}: {recall:.0%}\n")

    print("Per-question:")
    print(f"  {'res':4} {'score':>6} {'cov':>5}  question")
    for r in rows:
        item = r["item"]
        abstained = r["top_score"] <= 0.0 or r["coverage"] < args.min_coverage
        if item["answerable"]:
            ok = (not abstained) and _keyword_hit(r["answer"], item["gold_keywords"])
        else:
            ok = abstained
        print(f"  {'OK ' if ok else 'XX ':4} {r['top_score']:6.3f} "
              f"{r['coverage']:5.2f}  {item['q']}")

    ac, at, uc, ut = _evaluate_at(rows, args.min_coverage)
    print(f"\nAt min_coverage={args.min_coverage}:")
    print(f"  Answerable answered correctly: {ac}/{at} ({ac/at:.0%})")
    print(f"  Unanswerable abstained correctly: {uc}/{ut} ({uc/ut:.0%})")
    print(f"  Overall: {(ac + uc)}/{(at + ut)} ({(ac + uc)/(at + ut):.0%})")

    if args.sweep:
        print("\nThreshold sweep (min_coverage -> answerable / unanswerable / overall):")
        for thr in [x / 100 for x in range(30, 95, 5)]:
            ac, at, uc, ut = _evaluate_at(rows, thr)
            print(f"  {thr:.2f}  {ac}/{at}   {uc}/{ut}   "
                  f"{(ac + uc)}/{(at + ut)} ({(ac + uc)/(at + ut):.0%})")


if __name__ == "__main__":
    main()
