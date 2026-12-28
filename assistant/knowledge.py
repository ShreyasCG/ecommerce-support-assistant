"""Load the FAQ and policy documents and search them (RAG retrieval).

Three ways to rank passages (set with `mode`):
- "bm25":   keyword ranking (BM25).
- "dense":  meaning-based ranking with LSA vectors (see vectors.py).
- "hybrid": blend of both. BM25 handles exact words; vectors handle paraphrases.

Each mode returns a score, and `is_confident` decides whether the best match is good
enough to answer from. Below that, the bot offers a human instead of guessing.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import EMBEDDER, RETRIEVAL_MODE
from .text import tokenize
from .vectors import VectorStore, make_embedder

# Confidence thresholds per mode. Calibrated with eval/run_retrieval_eval.py.
THRESHOLDS = {"bm25": 2.0, "dense": 0.35, "hybrid": 0.40}
MIN_COVERAGE = 0.6        # used by bm25 mode only
HYBRID_BM25_WEIGHT = 0.5  # hybrid = w * bm25 (scaled 0..1) + (1 - w) * cosine
DEFAULT_DIMS = 64         # LSA dimensions (capped at the number of passages)


@dataclass(frozen=True)
class Passage:
    pid: str     # id used in logs, e.g. "faq:Q4.3" or "policy:Shipping Policy"
    title: str   # what the passage is about (question or section name)
    answer: str  # customer-facing text

    @property
    def search_text(self) -> str:
        return f"{self.title} {self.answer}"


_FAQ_QUESTION = re.compile(r"^\*\*(Q[\d.]+):\s*(.+?)\*\*\s*$")


def load_faq(path: Path) -> list[Passage]:
    """Each FAQ entry is a bold question line followed by an 'A:' line."""
    passages, qid, question = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _FAQ_QUESTION.match(line.strip())
        if match:
            qid, question = match.group(1), match.group(2).strip()
            continue
        if qid and line.startswith("A:"):
            passages.append(Passage(pid=f"faq:{qid}", title=question, answer=line[2:].strip()))
            qid, question = None, None
    return passages


def load_policies(path: Path) -> list[Passage]:
    """Each '## ' section becomes one passage; its bullet lines form the answer."""
    passages: list[Passage] = []
    title: str | None = None
    lines_in_section: list[str] = []

    def flush() -> None:
        if title and lines_in_section:
            passages.append(
                Passage(pid=f"policy:{title}", title=title, answer=" ".join(lines_in_section))
            )

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            flush()
            title = re.sub(r"^\d+\.\s*", "", line[3:])
            lines_in_section = []
        elif title and line and not line.startswith(("---", "#")):
            lines_in_section.append(line.lstrip("- ").strip())
    flush()
    return passages


class BM25:
    """Small BM25 ranker. Scores every document for a list of query terms."""

    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.n = len(docs)
        self.term_counts = [Counter(d) for d in docs]
        self.lengths = [len(d) for d in docs]
        self.avg_len = (sum(self.lengths) / self.n) if self.n else 1.0
        self.doc_freq: Counter = Counter()
        for doc in docs:
            self.doc_freq.update(set(doc))

    def _idf(self, term: str) -> float:
        df = self.doc_freq.get(term, 0)
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5))

    def scores(self, query_terms: list[str]) -> list[float]:
        result = []
        for counts, length in zip(self.term_counts, self.lengths):
            norm = self.k1 * (1 - self.b + self.b * length / self.avg_len)
            score = 0.0
            for term in set(query_terms):
                freq = counts.get(term, 0)
                if freq:
                    score += self._idf(term) * freq * (self.k1 + 1) / (freq + norm)
            result.append(score)
        return result


class KnowledgeBase:
    def __init__(self, passages: list[Passage], mode: str = RETRIEVAL_MODE,
                 embedder: str = EMBEDDER, dims: int = DEFAULT_DIMS):
        if mode not in THRESHOLDS:
            raise ValueError(f"mode must be one of {sorted(THRESHOLDS)}")
        self.passages = passages
        self.mode = mode
        self.bm25 = BM25([tokenize(p.search_text) for p in passages])
        # Embedders are only built when a vector mode is used.
        texts = [p.search_text for p in passages]
        self.embedder = make_embedder(embedder, texts, dims=dims) if mode != "bm25" else None
        self.store = (VectorStore([p.pid for p in passages], self.embedder.embed(texts))
                      if self.embedder is not None else None)

    @classmethod
    def from_files(cls, faq_path: Path, policy_path: Path, mode: str = RETRIEVAL_MODE,
                   embedder: str = EMBEDDER, dims: int = DEFAULT_DIMS) -> "KnowledgeBase":
        return cls(load_faq(faq_path) + load_policies(policy_path), mode=mode,
                   embedder=embedder, dims=dims)

    def _scores(self, query: str) -> np.ndarray:
        n = len(self.passages)
        bm25 = np.array(self.bm25.scores(tokenize(query)))
        if self.mode == "bm25":
            return bm25
        dense = self.store.scores(self.embedder.embed([query])[0])
        if self.mode == "dense":
            return dense
        top = bm25.max() if n else 0.0
        bm25_scaled = bm25 / top if top > 0 else bm25
        return HYBRID_BM25_WEIGHT * bm25_scaled + (1 - HYBRID_BM25_WEIGHT) * np.clip(dense, 0, None)

    def search(self, query: str, top_k: int = 3) -> list[tuple[Passage, float]]:
        scores = self._scores(query)
        order = np.argsort(-scores)[:top_k]
        return [(self.passages[i], float(scores[i])) for i in order if scores[i] > 0]

    def is_confident(self, query: str, passage: Passage, score: float) -> bool:
        """True when the best match is good enough to answer from."""
        if score < THRESHOLDS[self.mode]:
            return False
        if self.mode == "bm25":
            return self.coverage(query, passage) >= MIN_COVERAGE
        return True

    @staticmethod
    def coverage(query: str, passage: Passage) -> float:
        """Share of the question's words that appear in the passage (0 to 1).

        A high BM25 score can come from one rare word ("weather" in a delivery FAQ).
        Coverage catches that: most of the question must be about this passage.
        """
        query_terms = set(tokenize(query))
        if not query_terms:
            return 0.0
        return len(query_terms & set(tokenize(passage.search_text))) / len(query_terms)
