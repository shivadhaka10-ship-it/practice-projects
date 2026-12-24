"""Chunk retriever: builds a TF-IDF index over the doc chunks and returns the
top-k most similar chunks for a query."""

from .corpus import load_chunks
from .tfidf import TfidfIndex, tokenize


class Retriever:
    def __init__(self, docs_dir=None):
        self.chunks = load_chunks(docs_dir)
        self.index = TfidfIndex([tokenize(c["search_text"]) for c in self.chunks])

    def retrieve(self, query, k=4):
        qvec = self.index.query_vector(tokenize(query))
        scored = [(self.index.cosine(qvec, i), i) for i in range(len(self.chunks))]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [(score, self.chunks[i]) for score, i in scored[:k]]

    def coverage(self, query, retrieved):
        """idf-weighted fraction of the query's informative terms that actually
        appear in the retrieved chunks. Low coverage is the signal that the
        question is about something the docs don't cover."""
        q_tokens = set(tokenize(query))
        if not q_tokens:
            return 0.0
        seen = set()
        for _, ch in retrieved:
            seen.update(tokenize(ch["search_text"]))
        matched = sum(self.index.idf_of(t) for t in q_tokens if t in seen)
        total = sum(self.index.idf_of(t) for t in q_tokens)
        return matched / total if total else 0.0
