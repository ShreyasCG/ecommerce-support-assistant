"""Settings in one place. Change values here, not in the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"

FAQ_PATH = DATA_DIR / "faq.md"
POLICY_PATH = DATA_DIR / "policies.md"
PRODUCTS_PATH = DATA_DIR / "products.json"
ORDERS_PATH = DATA_DIR / "orders.json"  # synthetic mock orders

CONVERSATION_LOG = LOG_DIR / "conversations.jsonl"
ESCALATION_LOG = LOG_DIR / "escalations.jsonl"

SUPPORT_EMAIL = "support@example.com"
RETURN_WINDOW_DAYS = 7

# If the best knowledge-base match scores below this, the bot does not guess.
# It offers a human agent instead. Tuned with eval/run_eval.py.
RETRIEVAL_MIN_SCORE = 2.0
# ...and at least this share of the question's words must appear in the passage.
RETRIEVAL_MIN_COVERAGE = 0.6

# Retrieval: "bm25" (keyword ranking), "dense" (vectors only) or "hybrid" (both).
# Default is dense + sentence embeddings: best on eval/retrieval_results.md with 0% wrong answers.
RETRIEVAL_MODE = "dense"
# "sentence" (sentence-transformers, downloads a model once), "wordvec" (spaCy) or "lsa" (numpy only).
EMBEDDER = "sentence"

# Used only when ANTHROPIC_API_KEY is set.
DEFAULT_MODEL = "claude-haiku-5-5"
