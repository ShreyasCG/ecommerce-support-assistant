---
title: "E-commerce Customer Support Assistant: Technical Report"
author: "SHREYAS CG"
date: "December 2026"
---
## 1. Problem understanding and scope

Online stores get large volumes of repetitive questions: where is my order, how do I
return something, why was my payment debited, what does the monitor support. Answering
them by hand is slow and expensive. This project builds an assistant that resolves the
common cases on its own and hands everything else to a person, without guessing.

**In scope**

| Area | Examples | How it is handled |
|---|---|---|
| Orders | "Where is my order?", "Has ORD1002 shipped?" | Mock order tool |
| Returns | "How do I return…?", "I want to return ORD1001" | FAQ + return tool (7-day window) |
| Refunds and payments | "My payment failed but money was deducted" | FAQ + refund tool |
| Shipping, warranty, contact | "Do you charge for shipping?" | FAQ/policy retrieval |
| Products | "Does the 24-inch monitor have HDMI?" | Product catalog check |
| Escalation | "I want a human", "This is a scam" | Ticket, handoff |

**Out of scope:** automated cancellations and address changes, payments or refunds that
the bot initiates, legal or medical advice, and anything not in the knowledge base.

**Users:** shoppers using a chat widget (terminal prototype here), and the support team
that receives handoff tickets.

**Success criteria** (set before building):
1. Correct intent on common queries.
2. No invented policy facts. Wrong answers are worse than handoffs.
3. Order data shown only to the right customer.
4. A clear route to a human whenever the bot cannot help.

## 2. Data

All data is synthetic, supplied in the capstone dataset or written for testing.

| File | Use |
|---|---|
| `faq.md` (18 Q&A entries), `policies.md` (7 sections) | RAG knowledge base |
| `products.json` (5 products) | Product tool |
| `customer_queries_sample.csv` (6 labelled queries) | Provided intent evaluation |
| `orders.json` (6 mock orders, written for this project) | Order, refund and return tools |
| `test_queries.csv` (48 labelled queries), `retrieval_queries.csv` (39 labelled questions) | Our evaluation sets |

The order file includes a failed payment with a refund under reversal, a cancelled order,
and a delivered order outside the return window. These cover the decision branches.

## 3. System design

```
message → [order ID / email slots] → [intent rules] → route
   order intents   → ask for missing details → mock tool
   payment failure → FAQ answer + refund tool
   product         → catalog lookup + feature check
   policy          → retrieval → confidence gate → answer | offer handoff
   human / sensitive → ticket (handoff)
→ reply wording (template, or Claude rewording with no new facts)
→ conversation log (emails redacted)
```

**Agentic logic.** The assistant has a small set of tools and chooses one per turn with
explicit rules. It keeps state between turns: a pending request waiting for an order ID
or email, a pending handoff offer, and the last product mentioned. This is a basic
plan-act-observe loop. The rules are fixed and testable rather than generated.

**Why rules for routing.** Routing decides which data is shown and whether a
person is involved. Those decisions need to be predictable and easy to audit, and a
rule set can be tested line by line. The LLM is used only for wording.

**Prompt design.** When `ANTHROPIC_API_KEY` is set, the responder sends a system prompt
that requires: (a) use only facts in the draft; (b) keep IDs, amounts, dates and emails
exactly; (c) keep any human-handoff offer; (d) reply in the customer's language. The
prompt is in `assistant/responder.py`. This path is implemented but was not run against
the live API in this build, because no key was available. The offline path produces the
same facts and is fully tested.

## 4. Retrieval and embeddings (RAG)

The knowledge base holds 18 FAQ passages and 7 policy passages. Each FAQ entry is one
passage. Each policy section is one passage.

Three retrieval modes were built and compared on a labelled set of 31 questions with a
correct passage and 8 off-topic questions. Many questions were written as paraphrases.

| Mode | Embedder | Top-1 correct | Answered correctly | Off-topic answered wrongly |
|---|---|---|---|---|
| **Dense (default)** | **Sentence embeddings (all-MiniLM-L6-v2)** | **55%** | **55%** | **0%** |
| BM25 | Keywords, synonyms, coverage gate | 39% | 13% | 0% |
| Dense | LSA (numpy, our docs) | 42% | 42% | 25% |
| Dense | Averaged spaCy word vectors | 29% | 29% | 100% |
| Hybrid | Sentence embeddings + BM25 | 42% | 42% | 25% |
| Hybrid | LSA + BM25 | 42% | 42% | 25% |
| Hybrid | Word vectors + BM25 | 35% | 35% | 25% |

Sentence-embedding threshold sweep: 0.30 to 0.35 answers 55% with no wrong answers; 0.40
answers 52%; 0.50 answers 39%.

**Vector store.** Vectors live in a small numpy matrix with brute-force cosine search
(`assistant/vectors.py`). At this size it is fast. For thousands of passages, FAISS or
Chroma would be the next step.

**Findings.**
- *LSA cannot discriminate on this corpus.* With 26 passages, the SVD keeps almost every
  dimension, so vectors reflect word overlap. Off-topic questions score up to 0.99, the same
  range as correct answers (0.58 to 1.0). Fewer dimensions made it worse, not better.
- *Averaged word vectors blur long passages.* A short question averaged over a long FAQ
  answer matches the wrong passages. A word-alignment score was also tried and scored 19%
  top-1, so it was discarded.
- *Plain BM25 misses paraphrases.* "Courier" and "cash" do not appear in the documents.
  A hand-written synonym list fixed some of this. It raised BM25 top-1 from 23% to 39%.
  Those synonyms were written after reading the failed queries, so the gain is optimistic.
- *The confidence gate matters more than the ranker.* Without it, an off-topic question
  ("weather in Mumbai") was answered with a delivery FAQ line about weather conditions.
  Requiring most question words to appear in the passage removes this.

**Decision.** Dense retrieval with sentence embeddings is the default, at threshold 0.35. It
answers the most questions (55%) with no wrong answers on this set. It reads whole
sentences, so "courier arriving" can match "delivery" without a synonym list. BM25 stays as
the keyword fallback, and the brief's rule (a wrong answer costs more than a handoff) is
why the threshold sits in the flat range, not at the highest-recall point.

The earlier results (BM25 default, LSA, word vectors) were measured before the sentence model
was available. The sentence model was only reachable after Hugging Face access was granted.

## 5. Evaluation

### 5.1 Intent routing

| Set | Queries | Accuracy |
|---|---|---|
| Provided sample | 6 | 100% |
| Our labelled set | 48 | 97.9% (47/48) |

Per-intent results are in `eval/results.md`. Escalation was also checked: all 4 handoff
queries escalated, and no non-handoff query did.

The one miss is "When will my order arrive?", routed to `order_status`. This is a
deliberate rule choice (an "order" question with no ID asks for the ID). Accepting either
label would be reasonable.

### 5.2 End-to-end behaviour (scripted conversations)

`logs/sample_conversations.md` contains 8 transcripts. They show:
- asking for missing details, then answering;
- a return inside the window, registered with a return ID;
- a return outside the window, followed by an offer and a handoff;
- a failed payment: FAQ answer, then a refund lookup after the customer gives an email;
- a product follow-up: "144Hz" is not in the catalog, so the bot says so rather than
  guessing;
- a sensitive report escalated at once;
- an off-topic question answered with "not sure" and a handoff offer;
- a greeting followed by a policy question.

### 5.3 Tests

27 unit tests (`tests/test_assistant.py`) cover intent rules, ID and email extraction,
the return window, the privacy rule, product feature checks, multi-turn slots, escalation,
the off-topic guard, and the vector store (save, load, search). All pass.

## 6. Safety and ethics

- **Account privacy.** An order is shown only when the order ID and the email both match.
  A wrong email and a missing order get the same reply, so order IDs cannot be probed.
- **No invented facts.** Every number and policy comes from the data files. The LLM path
  is told to add nothing.
- **Logs.** Conversation logs redact email addresses. Logs are gitignored.
- **Sensitive issues go to people.** Fraud, scam, complaints and legal wording trigger an
  immediate handoff.
- **Honest limits.** Off-topic questions get "not sure" rather than a guess.

**Known gaps.** Email is checked as a shared secret, not a real login. A production system
would authenticate the customer first. Logs keep the message text (apart from emails), so
production would need a retention period and a review of what is stored.

## 7. Limitations

- Retrieval results come from 31 answerable and 8 off-topic questions. Treat the 0% wrong
  answers as a small-sample result.
- The threshold (0.35) was chosen on the same questions. Check it on fresh queries.
- The sentence model downloads from Hugging Face on first use. Anonymous downloads are
  rate-limited, so production needs an account or a bundled model.
- The synonym list, thresholds and test sets are small and were written by us. Results
  on real customer messages will be lower until they are tuned.
- Return requests are kept in memory and are lost when the process stops.
- The Claude reply path is untested against the live API.
- The browser interface uses Python's built-in server. It is for demos, not production traffic.

## 8. Future work

1. Evaluate the sentence model and the BM25 fallback on a fresh, unseen paraphrase set.
2. Collect and anonymise real queries to build an evaluation set that was not written by
   the team.
3. Use Claude's tool use in place of the rules, and compare intent accuracy and tool-call
   errors.
4. Add authentication and persistent storage for returns and tickets.

## 9. How to reproduce

```bash
pip install numpy
python3 -m unittest discover -s tests -v
python3 eval/run_eval.py
python3 eval/run_retrieval_eval.py
python3 eval/demo_conversations.py
python3 app.py
```

Optional: `pip install -r requirements.txt` for spaCy word vectors and the Claude SDK.
