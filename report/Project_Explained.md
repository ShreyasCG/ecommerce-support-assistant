---
title: "My Customer Support Assistant: Explained in Simple Words"
author: "SHREYAS CG"
date: "December 2026"
---

# What is this project?

Imagine you run an online shop. Every day, hundreds of customers ask the same few questions:

- "Where is my order?"
- "How do I return something?"
- "My payment failed, but the money was taken. What now?"

Answering these by hand takes a lot of time. My project is a **chatbot that answers these questions on its own**. When it cannot answer something safely, it passes the customer to a real person.

The main idea is simple: **it should never guess.** A wrong answer about money or orders makes customers angry. So when the bot is not sure, it says so and offers a human.

# What can it do?

It can help with six kinds of questions:

1. **Orders:** tell the customer where their order is and give the tracking number.
2. **Returns:** check if the order is still inside the 7-day return window, and create a return.
3. **Refunds and payments:** tell the customer the refund amount and when it will arrive.
4. **Shipping and warranty:** explain delivery charges and warranty rules.
5. **Products:** answer questions about a product, such as "Does this monitor have HDMI?"
6. **Handing over to a person:** when the customer asks for a human, or the matter is serious, such as a scam.

It cannot yet cancel orders or change addresses by itself. For these, it explains the rule and tells the customer to contact support.

# How does it work, step by step?

Think of the bot as a careful shop assistant. When a customer writes a message, it does five things:

1. **It asks for missing details.** To look up an order, it needs the order ID and the email used for it. If either is missing, it asks.
2. **It works out what the customer wants.** It reads the message and decides the topic, such as "return" or "refund".
3. **It picks the right helper.** Order questions go to the order lookup. Policy questions go to the shop's FAQ and policy documents. Product questions go to the product list.
4. **It checks how sure it is.** It answers only when it finds a clearly matching answer in the documents. If not, it offers a person.
5. **It replies, or opens a ticket.** A ticket is a note for the support team, with a number the customer can quote.

One rule runs through everything: **the code decides what to say, and every fact comes from the shop's own files.** The bot never makes up a price, a date or a policy.

# What is "retrieval"?

Retrieval means finding the right paragraph in the shop's documents before answering. My project tested three ways to do this:

- **Keyword search (BM25).** It looks for matching words. It was very safe, but it only answered about 13% of questions that were worded differently from the documents.
- **Sentence embeddings.** This method turns sentences into numbers that capture their meaning, so "courier arriving" can match "delivery". This was the best option. It answered **55%** of the test questions, and it gave **no wrong answers**.
- **Other methods.** I also tried simpler meaning-based methods. They gave wrong answers, so I did not use them.

I chose sentence embeddings as the default. The bot uses them to find the closest matching paragraph, and it only answers if the match is close enough.

# Why does the bot check how sure it is?

I learned this the hard way during testing. When I asked "What is the weather in Mumbai?", the bot found a delivery answer that mentioned weather conditions, and it answered with that. That was wrong.

The fix was a confidence check. The bot must find a strong match before it answers. Otherwise, it says it is not sure and offers a person.

# How well does it work?

I tested the bot in two ways:

- **Routing the question to the right topic:** it got **100%** of the six sample questions right, and **47 of 48** of my own test questions (97.9%).
- **Automatic tests:** the code has **27 automatic tests**, and all of them pass. They check things like the return window, the privacy rule, and the handoff to a person.

I want to be honest about this. I wrote the test questions myself, and the test set is small. These numbers show the bot works on what I tested. They do not prove it will work on every real customer message. Testing with real customer messages is the next step.

# How is customer information protected?

- **Order details are private.** The bot only shows an order when the order ID and the email both match. If someone types a wrong email, they get the same reply as a missing order. This stops people from guessing order numbers.
- **Emails are removed from the chat logs.**
- **Serious problems go to a person.** Fraud, scams and complaints are passed on straight away.

# What are the limits?

- **Small test set.** The results are a good start, not a final proof.
- **The threshold was picked on the same questions.** The "how sure is sure enough" setting was chosen using the test questions, so it may need adjusting with new questions.
- **The AI-written replies are not tested live.** The project can use Claude to make replies sound more natural. I did not test this, because I did not have an API key. The bot works fully without it.
- **Not a real login.** The email check is simple. A real shop would need customers to log in.
- **Returns are only remembered while the program runs.** They are lost when it stops.

# What would I do next?

1. Test the bot with new questions it has never seen, and check the confidence setting.
2. Collect real customer messages, with personal details removed, to build a better test set.
3. Try letting an AI model choose which helper to use, and compare it with my rules.
4. Add real customer login and save returns and tickets to a database.

# How do I run it?

The project is on GitHub at https://github.com/ShreyasCG/ecommerce-support-assistant

To run the browser version, install Python, then type:

```
python web_app.py
```

Then open http://127.0.0.1:8000 in a browser. The terminal version runs with `python app.py`.

# In one sentence

**My project is a shop support chatbot that answers common questions from the shop's own documents, looks up orders safely, and always hands over to a person when it is not sure.**
