"""Turn retrieved chunks into an answer.

Two modes:

* extractive (default, no network, no key): pick the sentence(s) from the
  retrieved chunks that best overlap the question. Deterministic and cheap.
* llm (optional): if ANTHROPIC_API_KEY is set and use_llm=True, send the
  retrieved context to the Claude API and return its grounded answer. Uses
  only the standard library (urllib), so there is no SDK to install.

Both modes abstain when retrieval is weak, so the system says "I couldn't
find this" instead of inventing an answer — the behaviour that matters most
for a document Q&A bot.
"""

import json
import os
import re
import urllib.request

from .tfidf import tokenize

ABSTAIN = "I couldn't find an answer to that in the Meridian documentation."
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def _sentences(text):
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]


def extractive_answer(query, retrieved, max_sentences=2):
    q_tokens = set(tokenize(query))
    candidates = []
    for score, ch in retrieved:
        for sent in _sentences(ch["text"]):
            s_tokens = set(tokenize(sent))
            if not s_tokens:
                continue
            overlap = len(q_tokens & s_tokens)
            if overlap == 0:
                continue
            # reward query overlap, keep retrieval score as a tie-breaker
            candidates.append((overlap + score, sent))
    if not candidates:
        return ABSTAIN
    candidates.sort(key=lambda x: x[0], reverse=True)
    chosen, seen = [], set()
    for _, sent in candidates[:max_sentences]:
        if sent not in seen:
            chosen.append(sent)
            seen.add(sent)
    return " ".join(chosen)


def llm_answer(query, retrieved, model=None):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    model = model or os.environ.get("MERIDIAN_LLM_MODEL", "claude-haiku-5-5")
    context = "\n\n".join(f"[source: {c['doc_id']}]\n{c['text']}" for _, c in retrieved)
    prompt = (
        "You answer questions about the Meridian product using ONLY the context "
        "below. If the answer is not in the context, reply exactly: "
        f"\"{ABSTAIN}\" Do not use outside knowledge.\n\n"
        f"Context:\n{context}\n\nQuestion: {query}\nAnswer:"
    )
    body = json.dumps({
        "model": model,
        "max_tokens": 500,
        "thinking": {"type": "disabled"},  # short lookups; keeps the limit for the answer
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=body,
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    if data.get("stop_reason") != "end_turn":
        return None  # cut off or declined: use the extractive answer instead
    return "".join(b["text"] for b in data["content"] if b["type"] == "text").strip()


def answer(query, retriever, k=4, min_coverage=0.50, use_llm=False):
    """Retrieve, decide whether to abstain, then answer.

    Returns a dict with the answer, the sources used, and the diagnostic
    scores so callers (and the evaluator) can see why it did what it did.
    """
    retrieved = retriever.retrieve(query, k=k)
    top_score = retrieved[0][0] if retrieved else 0.0
    coverage = retriever.coverage(query, retrieved)

    if top_score <= 0.0 or coverage < min_coverage:
        text = ABSTAIN
        abstained = True
    else:
        text = (use_llm and llm_answer(query, retrieved)) or extractive_answer(query, retrieved)
        abstained = text.strip() == ABSTAIN

    return {
        "answer": text,
        "abstained": abstained,
        "top_score": round(top_score, 4),
        "coverage": round(coverage, 4),
        "sources": [c["doc_id"] for _, c in retrieved],
    }
