"""Text helpers shared by retrieval and embeddings.

tokenize() is used on BOTH the documents and the customer's question, so the same
words always map to the same tokens.
"""
from __future__ import annotations

import re

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "be", "do", "does", "did", "i", "my", "me", "you",
    "your", "to", "of", "in", "on", "for", "and", "or", "it", "this", "that", "with", "how",
    "what", "can", "if", "at", "by", "from", "so", "there", "any", "will", "would", "should",
    "please", "about", "get", "s",
}

# Hand-written e-commerce synonyms. Keys and values are the tokens AFTER stemming.
# Written from general shopping vocabulary; see the README for the caveat on evaluation.
SYNONYMS = {
    "parcel": "order", "package": "order", "purchase": "order", "bought": "order",
    "shipment": "order",
    "courier": "deliver", "delivery": "deliver", "arrive": "deliver",
    "warehouse": "ship", "dispatch": "ship", "shipped": "ship", "shipping": "ship",
    "fee": "charge", "cost": "charge",
    "cash": "cod",
    "reimburse": "refund",
    "guarantee": "warranty",
    "helpdesk": "support", "help": "support", "helpline": "support", "reach": "contact",
    "transaction": "payment",
    "broken": "damaged", "defective": "damaged", "faulty": "damaged",
    "secure": "safe", "security": "safe",
    "private": "privacy", "mail": "email",
    "stop": "cancel",
    "village": "location", "area": "location",
}

# Multi-word phrases, replaced before splitting into words.
PHRASES = [
    ("send back", "return"), ("sent back", "return"), ("sending back", "return"),
    ("money back", "refund"), ("cash on delivery", "cod"),
    ("pin code", "location"), ("pincode", "location"),
]


def tokenize(text: str, use_synonyms: bool = True) -> list[str]:
    """Lowercase, map phrases, split into words, drop stopwords, strip plural 's'.

    use_synonyms=False keeps the customer's own words. Pretrained word vectors
    know "cash" and "courier"; they do not know our mapped forms like "cod".
    """
    lowered = text.lower()
    if use_synonyms:
        for phrase, replacement in PHRASES:
            lowered = lowered.replace(phrase, replacement)
    tokens = []
    for word in re.findall(r"[a-z0-9]+", lowered):
        if word in STOPWORDS:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        tokens.append(SYNONYMS.get(word, word) if use_synonyms else word)
    return tokens
