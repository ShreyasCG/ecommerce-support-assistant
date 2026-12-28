"""The support assistant. Routes each customer message to the right answer.

Flow for every message:
1. If the bot just offered a human agent and the customer said yes -> escalate.
2. If the bot is waiting for an order ID / email, fill them in from this message.
3. Classify the intent (intents.py).
4. Order questions -> ask for missing details -> call a mock tool (orders.py).
5. Policy/FAQ questions -> search the knowledge base (knowledge.py).
6. Product questions -> product catalog lookup (tools.py).
7. Nothing confident, or the customer asks for a human -> escalate with a ticket.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import templates as T
from .config import (
    CONVERSATION_LOG,
    ESCALATION_LOG,
    FAQ_PATH,
    ORDERS_PATH,
    POLICY_PATH,
    PRODUCTS_PATH,
    RETRIEVAL_MODE,
)
from .intents import classify, extract_email, extract_order_id
from .knowledge import KnowledgeBase
from .responder import make_responder
from .tools import OrderService, ProductCatalog

ORDER_INTENTS = {"order_status", "refund_status", "return_request", "cancel_order"}
AFFIRMATIVE = re.compile(r"^\s*(yes|yeah|yep|sure|please|connect)\b", re.IGNORECASE)
NEGATIVE = re.compile(r"^\s*(no|nope|not now)\b", re.IGNORECASE)
EMAIL_TEXT = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


@dataclass
class Reply:
    text: str
    intent: str
    tools: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    needs_info: bool = False
    escalated: bool = False
    ticket_id: str | None = None


def _append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


class SupportAssistant:
    def __init__(self, responder=None, orders: OrderService | None = None, log: bool = True):
        self.kb = KnowledgeBase.from_files(FAQ_PATH, POLICY_PATH, mode=RETRIEVAL_MODE)
        self.orders = orders or OrderService(ORDERS_PATH)
        self.catalog = ProductCatalog(PRODUCTS_PATH)
        self.responder = responder or make_responder()
        self.log = log
        self.session_id = uuid.uuid4().hex[:8]
        self.pending: dict | None = None      # order request waiting for details
        self.offer_handoff = False            # bot offered a human agent; waiting for yes/no
        self.last_product_id: str | None = None

    # ------------------------------------------------------------------ public
    def reply(self, message: str) -> Reply:
        message = (message or "").strip()
        if not message:
            result = Reply(text="Please type your question and I'll help.", intent="empty")
        else:
            result = self._route(message)
        result.text = self.responder.rephrase(message, result.text) if message else result.text
        if self.log and message:
            self._write_conversation_log(message, result)
        return result

    # ----------------------------------------------------------------- routing
    def _route(self, message: str) -> Reply:
        if self.offer_handoff:
            self.offer_handoff = False
            if AFFIRMATIVE.match(message):
                return self._handoff("customer accepted handoff offer")
            if NEGATIVE.match(message):
                return Reply(text="No problem. What else can I help with?", intent="out_of_scope")

        order_id = extract_order_id(message)
        email = extract_email(message)
        intent = classify(message, self.catalog)

        if self.pending:
            has_details = bool(order_id or email)
            if intent == "out_of_scope" or (has_details and intent in ORDER_INTENTS):
                intent = self.pending["intent"]
                order_id = order_id or self.pending.get("order_id")
                email = email or self.pending.get("email")
            self.pending = None

        if intent == "human_handoff":
            return self._handoff("customer asked for a human or raised a sensitive issue")
        if intent == "greeting":
            return Reply(text=T.GREETING, intent=intent)
        if intent in ORDER_INTENTS:
            return self._order_request(intent, order_id, email)
        if intent == "payment_failure":
            return self._payment_failure(message, order_id, email)
        if intent == "product_spec_query":
            return self._product_question(message)
        return self._policy_answer(intent, message)

    # ---------------------------------------------------------------- handlers
    def _order_request(self, intent: str, order_id: str | None, email: str | None) -> Reply:
        missing = []
        if not order_id:
            missing.append("order ID")
        if not email:
            missing.append("email address used for the order")
        if missing:
            self.pending = {"intent": intent, "order_id": order_id, "email": email}
            return Reply(text=T.ask_for(missing), intent=intent, needs_info=True)

        if intent == "order_status":
            res = self.orders.get_order_status(order_id, email)
            return Reply(T.order_status(res), intent, tools=["get_order_status"])
        if intent == "refund_status":
            res = self.orders.get_refund_status(order_id, email)
            return Reply(T.refund(res), intent, tools=["get_refund_status"])
        if intent == "return_request":
            res = self.orders.create_return_request(order_id, email)
            if res.get("reason") == "window_expired":
                self.offer_handoff = True
            return Reply(T.return_result(res, order_id), intent, tools=["create_return_request"])
        res = self.orders.get_order_status(order_id, email)  # cancel_order
        return Reply(T.cancel(res, order_id), intent, tools=["get_order_status"])

    def _payment_failure(self, message: str, order_id: str | None, email: str | None) -> Reply:
        reply = self._policy_answer("payment_failure", message)
        if order_id and email:
            res = self.orders.get_refund_status(order_id, email)
            reply.text += "\n\n" + T.refund(res)
            reply.tools.append("get_refund_status")
        elif order_id:
            self.pending = {"intent": "refund_status", "order_id": order_id, "email": None}
            reply.text += "\n\n" + T.ask_for(["email address used for the order"])
            reply.needs_info = True
        else:
            reply.text += "\n\n" + T.REFUND_HINT
        return reply

    def _product_question(self, message: str) -> Reply:
        product = self.catalog.find(message)
        if product is None and self.last_product_id:
            product = next(p for p in self.catalog.products if p["id"] == self.last_product_id)
        if product is None:
            return Reply(text=T.ASK_PRODUCT, intent="product_spec_query", needs_info=True)
        self.last_product_id = product["id"]
        check = self.catalog.check_features(product, message)
        return Reply(T.product(product, check), "product_spec_query", tools=["get_product_specs"])

    def _policy_answer(self, intent: str, message: str) -> Reply:
        hits = self.kb.search(message, top_k=1)
        if hits:
            passage, score = hits[0]
            if self.kb.is_confident(message, passage, score):
                return Reply(text=passage.answer, intent=intent, sources=[passage.pid])
        self.offer_handoff = True
        return Reply(text=T.FALLBACK, intent=intent)

    def _handoff(self, reason: str) -> Reply:
        ticket = f"TKT-{uuid.uuid4().hex[:6].upper()}"
        if self.log:
            _append_jsonl(ESCALATION_LOG, {
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "ticket_id": ticket,
                "session": self.session_id,
                "reason": reason,
            })
        return Reply(text=T.handoff(ticket), intent="human_handoff",
                     tools=["create_support_ticket"], escalated=True, ticket_id=ticket)

    # ------------------------------------------------------------------ logging
    def _write_conversation_log(self, message: str, reply: Reply) -> None:
        _append_jsonl(CONVERSATION_LOG, {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "session": self.session_id,
            "user": EMAIL_TEXT.sub("[email]", message),  # keep emails out of logs
            "intent": reply.intent,
            "tools": reply.tools,
            "sources": reply.sources,
            "escalated": reply.escalated,
            "ticket_id": reply.ticket_id,
            "bot": reply.text,
        })
