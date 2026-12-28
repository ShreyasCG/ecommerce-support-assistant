"""Reply templates. Every fact in a reply comes from the data files or the docs."""
from __future__ import annotations

from .config import RETURN_WINDOW_DAYS, SUPPORT_EMAIL

NOT_FOUND = ("I couldn't find an order that matches that order ID and email address. "
             "Please check both and try again.")
ASK_PRODUCT = ("Which product do you mean? For example: 24-inch Monitor, Wireless Earbuds, "
               "65W GaN Charger, Over-Ear Headphones or 20,000mAh Power Bank.")
GREETING = ("Hi! I can help with order status, returns, refunds, shipping, payments, warranty "
            "and product specs. What do you need?")
FALLBACK = ("I'm not sure I can answer that from our help content. I can help with orders, returns, "
            "refunds, shipping, payments, warranty and product specs. "
            "Would you like me to connect you with a support agent? (yes/no)")
REFUND_HINT = ("If you share your order ID and the email used for the order, "
               "I can check the refund status.")
OFFER_HANDOFF = "Would you like me to connect you with a support agent? (yes/no)"


def _join(items: list[str]) -> str:
    return ", ".join(items)


def ask_for(missing: list[str]) -> str:
    example = " (order IDs look like ORD1001)" if "order ID" in missing else ""
    return f"Sure, I can check that. Please share your {' and '.join(missing)}{example}."


def order_status(o: dict) -> str:
    if not o["found"]:
        return NOT_FOUND
    parts = [f"Order {o['order_id']} ({_join(o['items'])}) is currently **{o['status']}**."]
    if o.get("tracking_id"):
        parts.append(f"Tracking ID: {o['tracking_id']}.")
    if o.get("delivered_date"):
        parts.append(f"Delivered on {o['delivered_date']}.")
    elif o["status"] == "Shipped":
        parts.append("Standard delivery usually takes 3–6 business days.")
    return " ".join(parts)


def refund(r: dict) -> str:
    if not r["found"]:
        return NOT_FOUND
    oid = r["order_id"]
    if r["refund"] is None:
        status = r["payment_status"].replace("_", " ")
        return f"I don't see a refund on order {oid} yet. Its payment status is {status}."
    rf = r["refund"]
    return (f"The refund of ₹{rf['amount_inr']:,} for order {oid} is "
            f"**{rf['status'].replace('_', ' ')}**. Expected by {rf['expected_by']}. "
            f"Reference: {rf['reference']}.")


def return_result(res: dict, order_id: str) -> str:
    reason = res.get("reason")
    if res.get("ok"):
        return (f"Your return request for order {order_id} is registered (return ID {res['return_id']}). "
                "Our courier partner will schedule a pickup. Refunds are processed within "
                "3–7 business days after the item passes quality checks.")
    if reason == "not_found":
        return NOT_FOUND
    if reason == "not_delivered":
        return f"Returns can be requested after delivery. Order {order_id} is currently {res['status']}."
    if reason == "window_expired":
        return (f"Returns must be requested within {RETURN_WINDOW_DAYS} days of delivery. "
                f"Order {order_id} was delivered {res['days_since_delivery']} days ago, so it is outside "
                f"the return window. {OFFER_HANDOFF}")
    if reason == "already_requested":
        return f"A return request already exists for order {order_id} (return ID {res['return_id']})."
    return f"I couldn't create the return request. {OFFER_HANDOFF}"


def cancel(res: dict, order_id: str) -> str:
    if not res["found"]:
        return NOT_FOUND
    status = res["status"]
    if status in ("Processing", "Packed"):
        return (f"Order {order_id} is {status}, so it can still be cancelled (orders can be cancelled "
                f"until they ship). I can't cancel orders from this chat yet, so please email "
                f"{SUPPORT_EMAIL} with your order ID and ask for a cancellation.")
    if status == "Cancelled":
        return f"Order {order_id} is already cancelled."
    return (f"Order {order_id} is {status}, so it can no longer be cancelled. "
            "After delivery you can request a return if the item is eligible.")


def product(p: dict, check: dict) -> str:
    name = f"{p['name']} ({p['id']})"
    if check["missing"]:
        return (f"The catalog doesn't mention {_join(check['missing'])} for the {name}. "
                f"Please email {SUPPORT_EMAIL} to confirm before you buy.")
    if check["supported"]:
        return f"Yes. The catalog lists {_join(check['supported'])} for the {name}. {p['description']}"
    specs = "; ".join(f"{k.replace('_', ' ')}: {_value(v)}" for k, v in p["specs"].items())
    return (f"The {name} costs ₹{p['price_inr']:,}. {p['description']} "
            f"Specs: {specs}. Stock: {p['stock_status'].replace('_', ' ')}.")


def _value(v) -> str:
    return _join([str(x) for x in v]) if isinstance(v, list) else str(v)


def handoff(ticket: str) -> str:
    return (f"I've passed this to our support team (ticket {ticket}). "
            f"You can also email {SUPPORT_EMAIL} and quote the ticket ID.")
