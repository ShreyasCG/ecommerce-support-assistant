# E-commerce Customer Support Assistant

An AI support assistant for an online store. It answers common questions about orders,
returns, refunds, payments, shipping, warranty and products. It looks up order data with
mock tools, answers policy questions from the FAQ and policy documents (RAG), and hands
off to a human agent when it is unsure or when the customer asks for one.

It runs offline with no API key. Set `ANTHROPIC_API_KEY` and Claude writes the wording.
All data is synthetic.

## Quick start

```bash
cd ecommerce-support-assistant
pip install numpy                          # the only required package for BM25 mode
pip install sentence-transformers          # for the default sentence embeddings (first run downloads a model)
python3 app.py                             # chat in the terminal
python3 web_app.py                         # chat in the browser at http://127.0.0.1:8000
python3 -m unittest discover -s tests -v   # 27 tests
python3 eval/run_eval.py                   # intent accuracy      -> eval/results.md
python3 eval/run_retrieval_eval.py         # retrieval comparison -> eval/retrieval_results.md
python3 eval/demo_conversations.py         # sample transcripts   -> logs/sample_conversations.md
```

Optional extras:

```bash
pip install -r requirements.txt            # adds spaCy word vectors and the Anthropic SDK
export ANTHROPIC_API_KEY=your-key          # Claude writes the replies
export ANTHROPIC_MODEL=claude-haiku-5-5    # optional, this is the default
export SUPPORT_BOT_MODE=offline            # force offline replies even when a key is set
```

### Demo accounts (mock data in `data/orders.json`)

| Order | Email | Good for trying |
|---|---|---|
| ORD1001 | asha@example.com | Delivered 24 Dec, return allowed (7-day window) |
| ORD1002 | ravi@example.com | Shipped, tracking ID |
| ORD1003 | meera@example.com | Processing, not yet shipped (return refused) |
| ORD1004 | ravi@example.com | Cancelled, refund processed |
| ORD1005 | asha@example.com | Delivered 10 Dec, outside the return window |
| ORD1006 | meera@example.com | Payment failed but debited, refund under reversal |

Return-window examples use a fixed date (28 Dec 2026) in the tests and evals. In the live
app the real date is used, so ORD1001 stops being returnable after 31 Dec 2026. Edit
`data/orders.json` to change this.

## How it works

```
customer message
   │
   ├─ waiting for order ID / email?  → fill in the details from this message
   ├─ bot offered a human and customer said yes? → escalate
   │
   ├─ intent (rule-based, assistant/intents.py)
   │     ├─ order_status / refund_status / return_request / cancel_order
   │     │       → ask for order ID + email if missing → mock tool (assistant/tools.py)
   │     ├─ payment_failure → FAQ answer (RAG) + refund lookup if order is known
   │     ├─ product_spec_query → product catalog check (is the feature listed?)
   │     ├─ greeting / human_handoff
   │     └─ policy questions (returns, shipping, warranty, contact, …)
   │             → retrieval over FAQ + policies (assistant/knowledge.py)
   │             → answer only if the match is confident; else offer a human
   │
   └─ reply text (assistant/responder.py)
         offline: the template text as is
         Claude:  rewrites the template to sound natural, without adding facts
```

**The design rule:** code decides *what* to say (intents, tools, retrieval, escalation).
The LLM only decides *how it sounds*. The bot never invents a policy, price or date, and
a wrong answer costs more than a handoff.

### Retrieval (RAG)

Three ranking modes, chosen in `assistant/config.py` (`RETRIEVAL_MODE`):

| Mode | How it ranks | Where |
|---|---|---|
| `dense` (**default**) | Cosine similarity between sentence vectors, in a small vector store | `vectors.py` |
| `bm25` | Keyword ranking, plus a word-coverage check | `knowledge.py` |
| `hybrid` | Blend of BM25 and vector scores | `knowledge.py` |

Vectors come from one of three embedders (`EMBEDDER` in config):
- `sentence` (**default**): `all-MiniLM-L6-v2` from sentence-transformers. It reads whole
  sentences. The first run downloads a ~90 MB model from Hugging Face. Needs
  `requirements.txt` installed.
- `wordvec`: average of pretrained word vectors (spaCy `en_core_web_md`, 300 dimensions).
- `lsa`: TF-IDF reduced with SVD on our own documents. Needs only numpy.

Both sides (documents and questions) pass through the same tokenizer (`text.py`), which
removes stopwords, strips plurals and maps shopping synonyms (for example "courier" →
"deliver", "cash" → "cod"). The synonym list is hand-written.

**Confidence check.** A passage is only used when its score is high enough: cosine ≥ 0.35
in dense mode, and BM25 ≥ 2.0 with at least 60% of the question's words in the passage in
BM25 mode. This stops an unrelated question ("weather") from pulling in a FAQ answer.

### Tools (mock back end)

| Tool | Purpose |
|---|---|
| `get_order_status(order_id, email)` | Status, tracking ID, dates |
| `get_refund_status(order_id, email)` | Refund amount, status, expected date |
| `create_return_request(order_id, email)` | Checks the 7-day window and delivery status, then issues a return ID |
| `get_product_specs(query)` | Finds a product from the catalog and checks feature words |
| `create_support_ticket` | Escalation: writes to `logs/escalations.jsonl` and returns a ticket ID |

**Privacy:** an order is shown only when both the order ID and the email match. A wrong
email and a missing order return the same message, so nobody can use the bot to find out
which order IDs exist. Emails are removed from the conversation logs.

### Escalation (the "clear fallback")

The bot hands off to a human when:
- the customer asks for a human, or mentions fraud, a scam, a complaint or legal action;
- the bot is not confident in its answer. It asks "Would you like a support agent?" and
  escalates if the customer says yes;
- a return is outside the window and the customer wants it reviewed.

It never guesses a policy. Out-of-scope questions (for example, the weather) get a
"not sure" reply with the handoff offer.

## Evaluation

### Intent routing (`eval/results.md`)

| Set | Queries | Intent accuracy |
|---|---|---|
| Provided sample (`eval/sample_queries.csv`) | 6 | 100% |
| Our test set (`eval/test_queries.csv`) | 48 | 97.9% (47/48) |

The one miss: "When will my order arrive?" goes to `order_status`, not `delivery_time`.
The rule treats "my order" as an order question, which is the better answer when an order
ID is given. The test set was written by us and is small, so treat these as sanity checks.

### Retrieval (`eval/retrieval_results.md`)

31 questions where a specific FAQ or policy passage is the right answer, plus 8 off-topic
questions. Many of the 31 are paraphrased so they do not reuse the document wording.

| Mode | Embedder | Top-1 correct | Answered correctly | Off-topic answered wrongly |
|---|---|---|---|---|
| **dense (default)** | **sentence** | **55%** | **55%** | **0%** |
| bm25 | keywords + synonyms | 39% | 13% | 0% |
| dense | lsa | 42% | 42% | 25% |
| dense | wordvec | 29% | 29% | 100% |
| hybrid | sentence | 42% | 42% | 25% |
| hybrid | lsa | 42% | 42% | 25% |
| hybrid | wordvec | 35% | 35% | 25% |

**Reading the table.** The sentence model is the only option that answers many questions
and gives no wrong answers on this set, so it is the default. The threshold sweep in
`eval/retrieval_results.md` shows 0.30 to 0.35 as the flat range with no wrong answers. BM25
is the safe fallback. Averaged word vectors do worst at the default threshold.

**Synonyms were added after seeing failures.** Before the synonym list, BM25 top-1 was 23%.
That list was written by reading the failed queries, so the gain on this test set is
optimistic. A fair test needs new, unseen paraphrases.

Unit tests: 27 tests in `tests/test_assistant.py`. They cover intent rules, ID and email
extraction, the return window, privacy checks, product feature checks, multi-turn slot
filling, escalation, the off-topic guard, and the vector store.

## Project structure

```
ecommerce-support-assistant/
├── app.py                       # terminal chat
├── web_app.py                   # browser chat (standard library only)
├── docs/DEMO.md                 # 5-minute demo script
├── assistant/
│   ├── agent.py                 # routing: the main logic
│   ├── intents.py               # intent rules, order ID and email extraction
│   ├── knowledge.py             # FAQ/policy loading, BM25 + vector retrieval, confidence check
│   ├── vectors.py               # embedders (sentence-transformers, spaCy word vectors, LSA) and the vector store
│   ├── text.py                  # tokenizer, stopwords, synonyms (shared by retrieval)
│   ├── tools.py                 # mock order, refund, return and product tools
│   ├── templates.py             # reply wording (every fact comes from the data)
│   ├── responder.py             # offline text, or Claude rewording
│   └── config.py                # thresholds, retrieval mode, paths, support email
├── data/
│   ├── faq.md                   # RAG knowledge base
│   ├── policies.md              # RAG knowledge base
│   ├── products.json            # product catalog (sample)
│   ├── orders.json              # mock orders (synthetic)
│   └── DATASET_README.md        # original dataset description
├── eval/
│   ├── run_eval.py              # intent accuracy report
│   ├── run_retrieval_eval.py    # retrieval mode comparison and threshold sweep
│   ├── demo_conversations.py    # scripted sample conversations
│   ├── sample_queries.csv       # provided queries
│   ├── test_queries.csv         # our labelled intent queries
│   ├── retrieval_queries.csv    # our labelled retrieval questions
│   ├── results.md               # intent evaluation output
│   └── retrieval_results.md     # retrieval evaluation output
├── report/TECHNICAL_REPORT.md   # technical report
├── tests/test_assistant.py      # unit tests
├── requirements.txt
└── logs/                        # conversation and escalation logs (gitignored, except the sample file)
```

## Limitations (honest list)

- **Retrieval results come from 31 answerable and 8 off-topic questions.** The sentence
  model's 0% wrong answers is a small-sample result. Real traffic will show more misses.
- **The sentence model downloads from Hugging Face on first use.** Hugging Face warned about
  anonymous download limits. Log in to avoid throttling. The model is cached afterwards.
- **The sentence model's threshold (0.35) was picked from the same 39 questions.** Check it
  on fresh queries before relying on it.
- **Synonym list and thresholds were tuned on our small set.** Expect them to need work
  on real customer messages.
- **The Claude reply path is written but not tested against the live API** (no key here).
  The offline path is fully tested.
- **Intent rules are hand-written.** They handle the labelled queries well, but phrasing
  they never saw can still be missed.
- **Email matching is a simple check, not real login.** A real system would authenticate
  the customer first.
- **Cancellations and address changes are not automated.** The bot explains the policy and
  points to support.
- **Return requests are kept in memory** and disappear when the process stops.

## Next steps

1. Evaluate the sentence model and the BM25 fallback on a fresh, unseen paraphrase set.
2. Collect real customer messages (anonymised) to replace our hand-written test sets.
3. Let Claude choose tools itself (tool use) instead of the rules, and compare accuracy.
