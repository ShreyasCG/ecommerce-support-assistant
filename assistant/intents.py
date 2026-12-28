"""Find what the customer wants (intent), and pull out order IDs and emails.

Intent detection is rule-based. The rules are checked from top to bottom, and the
first match wins. The order matters: a refund question that mentions an order is
a refund intent, not an order-status intent.
"""
from __future__ import annotations

import re

ORDER_ID_RE = re.compile(r"\bORD[-\s]?(\d{4,})\b", re.IGNORECASE)
ORDER_NUMBER_RE = re.compile(r"\border\s*(?:id|no\.?|number|#)\s*(?:is\s*)?:?\s*#?(\d{4,})\b", re.IGNORECASE)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

PATTERNS = {
    "handoff": r"\b(human|real person|representative|supervisor|manager|speak to (someone|somebody|a person)|talk to (someone|somebody|a person))\b"
               r"|\b(fraud|scam|unauthori[sz]ed|stolen|hacked|lawyer|legal action|police|complaint|consumer forum)\b",
    "payment_failure": r"payment\W+(\w+\W+)?(failed|failure|declined|unsuccessful|didn'?t go through|not successful)"
                       r"|\b(debited|double[- ]?charged)\b|\b(money|amount)\b\W+(\w+\W+){0,2}(deducted|cut)\b",
    "refund": r"\b(refunds?|money back|reversal)\b",
    "return": r"\b(returns?|returning|replace|replacement|exchange|send (it |them |this )?back)\b",
    "return_action": r"\b(i want|i need|i'd like|i would like|please|initiate|start|raise|request|create|file)\b",
    "cancel": r"\bcancel\w*",
    "address": r"\b(change|update|modify|edit)\b.*\baddress\b",
    "order_status": r"\b(where is|where's|track|tracking|shipped|delivered yet|out for delivery|my (order|package|parcel|delivery)"
                    r"|status of (my|the)|check (the )?(order|status))\b",
    "delivery_time": r"\b(how long|how many days|delivery time|delivery takes|estimated (delivery|arrival)|when will .*(deliver|arriv)"
                     r"|do you deliver|deliver to|pin ?code)",
    "shipping_charges": r"\b(shipping|delivery) (charges?|fees?|costs?|rates?)\b|\bcharge (for|me for) (shipping|delivery)\b"
                        r"|\bfree shipping\b|\bshipping\b.*\bfree\b",
    "payment_methods": r"\bpayment (methods?|options?|modes?)\b|\bcash on delivery\b|\bcod\b|\bupi\b|\bnet ?banking\b"
                       r"|\bwallets?\b|\bdo you accept\b|\bpay (with|by|using)\b",
    "warranty": r"\bwarrant(y|ies)\b|\bguarantee\b",
    "contact": r"\bcontact\b|\bcustomer (support|care|service)\b|\bhelpline\b|\bsupport (email|number|team|channel)\b|\breach (you|support|out)\b",
    "product_spec": r"\b(spec|specs|specification|hdmi|vga|usb|bluetooth|battery|resolution|refresh|screen size|colou?r|ipx"
                    r"|waterproof|water resistance|watt|mah|ports?|cable|weight|dimensions?|in stock|stock|available)\b",
    "greeting": r"^\s*(hi|hello|hey|namaste|good (morning|afternoon|evening))\b",
}


def _has(name: str, text: str) -> bool:
    return re.search(PATTERNS[name], text, re.IGNORECASE) is not None


def extract_order_id(text: str) -> str | None:
    match = ORDER_ID_RE.search(text) or ORDER_NUMBER_RE.search(text)
    return f"ORD{match.group(1)}" if match else None


def extract_email(text: str) -> str | None:
    match = EMAIL_RE.search(text)
    return match.group(0).lower() if match else None


def classify(text: str, catalog=None) -> str:
    """Return one intent label. `catalog` (optional) lets product names count as product questions."""
    if _has("handoff", text):
        return "human_handoff"
    if _has("payment_failure", text):
        return "payment_failure"
    if _has("refund", text):
        return "refund_status"
    if _has("return", text):
        return "return_request" if _has("return_action", text) else "return_process"
    if _has("cancel", text):
        return "cancel_order"
    if _has("address", text):
        return "address_change"
    if _has("order_status", text):
        return "order_status"
    if _has("delivery_time", text):
        return "delivery_time"
    if _has("shipping_charges", text):
        return "shipping_charges"
    if _has("payment_methods", text):
        return "payment_methods"
    if _has("warranty", text):
        return "warranty"
    if _has("contact", text):
        return "contact_support"
    if _has("product_spec", text) or (catalog is not None and catalog.find(text)):
        return "product_spec_query"
    if _has("greeting", text):
        return "greeting"
    return "out_of_scope"
