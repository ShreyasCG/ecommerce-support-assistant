"""Turns a drafted reply into the final text.

The bot decides WHAT to say (intents, tools, retrieval) with plain code.
The responder only decides HOW it sounds:

- OfflineResponder: returns the draft unchanged. No API key needed. Used by tests and evals.
- ClaudeResponder: asks Claude to make the draft sound natural, without adding facts.
  Used when ANTHROPIC_API_KEY is set. If the API fails, it falls back to the draft.
"""
from __future__ import annotations

import importlib.util
import logging
import os

from .config import DEFAULT_MODEL

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the customer support assistant for an e-commerce store.
Rewrite the DRAFT reply so it reads naturally and warmly, in at most 4 sentences.
Rules:
- Use only facts that appear in the DRAFT. Do not add policies, prices, dates or promises.
- Keep every order ID, return ID, ticket ID, amount, date and email address exactly as written.
- If the DRAFT offers a human agent, keep that offer.
- Reply in the same language as the customer's message."""


class OfflineResponder:
    name = "offline (rule-based, no API)"

    def rephrase(self, question: str, draft: str) -> str:
        return draft


class ClaudeResponder:
    name = "Claude"

    def __init__(self) -> None:
        import anthropic  # imported here so the project works without the package

        self.client = anthropic.Anthropic()
        self.model = os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)

    def rephrase(self, question: str, draft: str) -> str:
        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=400,
                system=SYSTEM_PROMPT,
                messages=[{
                    "role": "user",
                    "content": f"Customer message:\n{question}\n\nDRAFT:\n{draft}",
                }],
            )
            text = "".join(b.text for b in message.content if b.type == "text").strip()
            return text or draft
        except Exception as exc:  # the bot must keep working if the API is down
            log.warning("LLM unavailable, using draft reply: %s", exc)
            return draft


def make_responder():
    """Use Claude when a key and the package are present. Set SUPPORT_BOT_MODE=offline to force offline."""
    forced_offline = os.getenv("SUPPORT_BOT_MODE", "auto").lower() == "offline"
    has_key = bool(os.getenv("ANTHROPIC_API_KEY"))
    has_package = importlib.util.find_spec("anthropic") is not None
    if not forced_offline and has_key and has_package:
        return ClaudeResponder()
    return OfflineResponder()
