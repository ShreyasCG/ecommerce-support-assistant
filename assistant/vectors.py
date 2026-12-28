"""Dense vectors (embeddings) and a small vector store. Uses only numpy.

Method: LSA (latent semantic analysis).
1. Each text becomes a TF-IDF vector (word weights, rare words count more).
2. A truncated SVD squeezes those vectors into a few dense dimensions.
3. Texts that share meaning in the corpus end up close together (cosine similarity).

No model download is needed. Its limit: it only learns word relations that
appear in the documents themselves. A neural model (sentence-transformers) would
generalise further; it can be dropped in behind the same `embed` interface.
"""
from __future__ import annotations

import math
from collections import Counter

import numpy as np

from .text import tokenize


class LSAEmbedder:
    def __init__(self, dims: int = 64):
        self.dims = dims
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray | None = None
        self.components: np.ndarray | None = None  # (dims, vocab)

    def _tfidf(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), len(self.vocab)))
        for row, text in enumerate(texts):
            for term, count in Counter(tokenize(text)).items():
                col = self.vocab.get(term)
                if col is not None:
                    matrix[row, col] = (1 + math.log(count)) * self.idf[col]
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.where(norms == 0, 1, norms)

    def fit(self, texts: list[str]) -> "LSAEmbedder":
        doc_terms = [set(tokenize(t)) for t in texts]
        terms = sorted(set().union(*doc_terms))
        self.vocab = {term: i for i, term in enumerate(terms)}
        df = np.array([sum(term in d for d in doc_terms) for term in terms], dtype=float)
        self.idf = np.log((1 + len(texts)) / (1 + df)) + 1.0
        tfidf = self._tfidf(texts)
        _, _, vt = np.linalg.svd(tfidf, full_matrices=False)
        self.dims = min(self.dims, vt.shape[0])
        self.components = vt[: self.dims]
        return self

    def embed(self, texts: list[str]) -> np.ndarray:
        dense = self._tfidf(texts) @ self.components.T
        norms = np.linalg.norm(dense, axis=1, keepdims=True)
        return dense / np.where(norms == 0, 1, norms)


class VectorStore:
    """Keeps one normalised vector per item and returns the closest ones.

    At this scale (tens of passages) a brute-force matrix product is fast enough.
    For thousands of passages, use FAISS or Chroma instead.
    """

    def __init__(self, ids: list[str], vectors: np.ndarray):
        self.ids = list(ids)
        self.vectors = vectors

    def scores(self, query_vector: np.ndarray) -> np.ndarray:
        return self.vectors @ query_vector

    def save(self, path) -> None:
        np.savez(path, vectors=self.vectors, ids=np.array(self.ids))

    @classmethod
    def load(cls, path) -> "VectorStore":
        data = np.load(path, allow_pickle=False)
        return cls(list(data["ids"]), data["vectors"])


class WordVectorEmbedder:
    """Average of pretrained word vectors (spaCy en_core_web_md, 300 dimensions).

    Each word has a vector learned from large amounts of English text, so related
    words ("courier" and "delivery") land close together even if the documents only
    use one of them. A text's vector is the average of its word vectors.
    Needs: pip install spacy + the en_core_web_md model (see requirements.txt).
    """

    def __init__(self, model_name: str = "en_core_web_md"):
        import spacy  # imported here so the rest of the project works without it

        self.nlp = spacy.load(model_name)
        self.dims = int(self.nlp.vocab.vectors.shape[1])

    def fit(self, texts: list[str]) -> "WordVectorEmbedder":
        return self  # pretrained: nothing to learn from our documents

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dims))
        for row, text in enumerate(texts):
            vectors = []
            for word in tokenize(text, use_synonyms=False):
                lexeme = self.nlp.vocab[word]
                if lexeme.has_vector:
                    vectors.append(lexeme.vector)
            if vectors:
                out[row] = np.mean(vectors, axis=0)
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


_SENTENCE_MODELS: dict = {}  # load each model once per process, not once per assistant


class SentenceEmbedder:
    """Sentence-level neural embeddings (sentence-transformers, all-MiniLM-L6-v2 by default).

    Unlike word vectors, the model reads whole sentences, so "courier arriving" and
    "delivery" can match without a synonym list. Needs: pip install sentence-transformers
    and a one-time model download from huggingface.co.
    """

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer

        if model_name not in _SENTENCE_MODELS:
            _SENTENCE_MODELS[model_name] = SentenceTransformer(model_name)
        self.model = _SENTENCE_MODELS[model_name]
        self.dims = int(self.model.get_embedding_dimension())

    def fit(self, texts: list[str]) -> "SentenceEmbedder":
        return self  # pretrained: nothing to fit

    def embed(self, texts: list[str]) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vectors, dtype=float)


def make_embedder(name: str, texts: list[str], dims: int = 64):
    """'sentence' (neural, needs sentence-transformers), 'wordvec' (spaCy) or 'lsa' (numpy only)."""
    if name == "sentence":
        return SentenceEmbedder().fit(texts)
    if name == "wordvec":
        return WordVectorEmbedder().fit(texts)
    if name == "lsa":
        return LSAEmbedder(dims=dims).fit(texts)
    raise ValueError(f"unknown embedder: {name}")
