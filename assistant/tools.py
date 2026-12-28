"""Mock back-end tools: order lookup, refund status, return requests, product specs.

In production these would call the order and catalog APIs. Here they read JSON
files, so the whole project runs offline.

Security rule: an order is only shown when BOTH the order ID and the email on the
order match. A wrong email and a missing order return the same answer, so the
bot cannot be used to find out which order IDs exist.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date
from pathlib import Path

from .config import RETURN_WINDOW_DAYS
from .knowledge import tokenize

# Words that describe a question, not a product feature.
QUESTION_WORDS = {
    "what", "whats", "s", "tell", "much", "price", "cost", "have", "has", "does", "support",
    "supports", "available", "which", "there", "got", "include", "includes", "come", "comes",
    "work", "works", "product", "item", "one", "its", "their", "good", "why", "when", "where",
    "who", "give", "show", "list", "details", "detail", "info", "information", "spec", "specs",
    "also", "need", "want", "like", "more", "make", "per", "rate", "stock",
}
# Words that mean the same thing as a catalog word (after tokenize()).
ALIASES = {
    "earphone": "earbud", "bud": "earbud", "headset": "headphone",
    "screen": "monitor", "display": "monitor", "powerbank": "power", "colour": "color",
}
PRODUCT_ID_RE = re.compile(r"\bP\d{4}\b", re.IGNORECASE)


def _terms(text: str) -> set[str]:
    return {ALIASES.get(t, t) for t in tokenize(text)}


class OrderService:
    def __init__(self, path: Path, today: date | None = None):
        orders = json.loads(path.read_text(encoding="utf-8"))
        self._orders = {order["order_id"]: order for order in orders}
        self._today = today  # set in tests; None means the real date
        self._return_ids: dict[str, str] = {}

    def today(self) -> date:
        return self._today or date.today()

    def _verify(self, order_id: str | None, email: str | None) -> dict | None:
        order = self._orders.get((order_id or "").upper())
        if order is None or (email or "").strip().lower() != order["customer_email"].lower():
            return None
        return order

    def get_order_status(self, order_id: str, email: str) -> dict:
        order = self._verify(order_id, email)
        if order is None:
            return {"found": False}
        return {
            "found": True,
            "order_id": order["order_id"],
            "status": order["status"],
            "items": [item["name"] for item in order["items"]],
            "shipped_date": order["shipped_date"],
            "delivered_date": order["delivered_date"],
            "tracking_id": order["tracking_id"],
        }

    def get_refund_status(self, order_id: str, email: str) -> dict:
        order = self._verify(order_id, email)
        if order is None:
            return {"found": False}
        return {
            "found": True,
            "order_id": order["order_id"],
            "payment_status": order["payment"]["status"],
            "refund": order["refund"],
        }

    def create_return_request(self, order_id: str, email: str) -> dict:
        order = self._verify(order_id, email)
        if order is None:
            return {"ok": False, "reason": "not_found"}
        oid = order["order_id"]
        if oid in self._return_ids:
            return {"ok": False, "reason": "already_requested", "return_id": self._return_ids[oid]}
        if order["status"] != "Delivered":
            return {"ok": False, "reason": "not_delivered", "status": order["status"]}
        days = (self.today() - date.fromisoformat(order["delivered_date"])).days
        if days > RETURN_WINDOW_DAYS:
            return {"ok": False, "reason": "window_expired", "days_since_delivery": days}
        return_id = f"RET-{uuid.uuid4().hex[:6].upper()}"
        self._return_ids[oid] = return_id
        return {"ok": True, "return_id": return_id}


class ProductCatalog:
    def __init__(self, path: Path):
        self.products = json.loads(path.read_text(encoding="utf-8"))

    def find(self, text: str) -> dict | None:
        """Return the product whose name shares the most words with the text (or match a P-id)."""
        match = PRODUCT_ID_RE.search(text)
        if match:
            for product in self.products:
                if product["id"].lower() == match.group(0).lower():
                    return product
        query = _terms(text)
        best, best_overlap = None, 0
        for product in self.products:
            overlap = len(query & _terms(product["name"]))
            if overlap > best_overlap:
                best, best_overlap = product, overlap
        return best

    def check_features(self, product: dict, text: str) -> dict:
        """Which words in the question are product features, and does the catalog mention them?"""
        name_terms = _terms(product["name"])
        catalog_terms = _terms(json.dumps(product))
        candidates = [
            t for t in _terms(text)
            if t not in name_terms and t not in QUESTION_WORDS
        ]
        return {
            "checked": candidates,
            "supported": [t for t in candidates if t in catalog_terms],
            "missing": [t for t in candidates if t not in catalog_terms],
        }
