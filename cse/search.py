"""BM25 keyword search inside one source."""

from __future__ import annotations

import re

from rank_bm25 import BM25Okapi

from cse.types import Record

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    "a an the is are was were be of to in on for and or with by at it this that what why how "
    "who when which does do did from as".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class BM25Index:
    def __init__(self, records: list[Record]) -> None:
        self.records = records
        self.tokens = [tokenize(f"{r.topic or ''} {r.text}") for r in records]
        self.bm25 = BM25Okapi(self.tokens or [[]])

    def search(self, query: str, k: int) -> list[Record]:
        if not self.records:
            return []
        terms = tokenize(query)
        scores = self.bm25.get_scores(terms)
        # BM25 idf is zero for terms in half the corpus, so match on term overlap, rank by score
        hits = [i for i in range(len(self.records)) if set(terms) & set(self.tokens[i])]
        hits.sort(key=lambda i: scores[i], reverse=True)
        return [self.records[i] for i in hits[:k]]
