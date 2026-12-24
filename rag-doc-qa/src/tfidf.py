"""A small, dependency-free TF-IDF vectoriser with cosine similarity.

Kept deliberately simple and readable: no numpy, no scikit-learn, so the
sample runs on a bare Python install. The maths is standard:

    tf(t, d)   = count(t in d) / len(d)
    idf(t)     = log((1 + N) / (1 + df(t))) + 1      (smoothed)
    weight     = tf * idf
    score      = cosine(query_vector, doc_vector)
"""

import math
import re
from collections import Counter

# A short stop-word list. Small on purpose — over-aggressive stop-word removal
# hurts short technical queries ("what is the rate limit").
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "its", "long", "many",
    "me", "much", "my", "of", "on", "or", "the", "to", "use", "using",
    "what", "when", "where", "which", "who", "why", "with", "you", "your",
}

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")


def tokenize(text):
    """Lowercase, keep alphanumerics plus internal . and - (so 'HMAC-SHA256'
    and '99.95' survive as single tokens), then drop stop words."""
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


class TfidfIndex:
    def __init__(self, docs_tokens):
        self.n = len(docs_tokens)
        df = Counter()
        for toks in docs_tokens:
            df.update(set(toks))
        self.idf = {t: math.log((1 + self.n) / (1 + c)) + 1 for t, c in df.items()}
        # idf to assign to out-of-vocabulary query terms: as informative as the
        # rarest term seen. This is what lets the system notice a question is
        # about something the docs never mention.
        self.idf_oov = (max(self.idf.values()) if self.idf else 1.0)
        self.doc_vecs = [self._vector(toks) for toks in docs_tokens]
        self.doc_norms = [self._norm(v) for v in self.doc_vecs]

    def _vector(self, toks):
        if not toks:
            return {}
        tf = Counter(toks)
        n = len(toks)
        return {t: (c / n) * self.idf.get(t, 0.0) for t, c in tf.items()}

    @staticmethod
    def _norm(vec):
        return math.sqrt(sum(w * w for w in vec.values()))

    def query_vector(self, toks):
        return self._vector(toks)

    def idf_of(self, token):
        return self.idf.get(token, self.idf_oov)

    def cosine(self, qvec, doc_i):
        dvec = self.doc_vecs[doc_i]
        dnorm = self.doc_norms[doc_i]
        qnorm = self._norm(qvec)
        if qnorm == 0 or dnorm == 0:
            return 0.0
        smaller, larger = (qvec, dvec) if len(qvec) < len(dvec) else (dvec, qvec)
        dot = sum(w * larger.get(t, 0.0) for t, w in smaller.items())
        return dot / (qnorm * dnorm)
