# Demo guide (5 minutes)

## Setup

```bash
pip install numpy sentence-transformers   # first run downloads a ~90 MB model once
python3 web_app.py                        # then open http://127.0.0.1:8000
```

Terminal version: `python3 app.py`.

## Script

| # | Type this | What to point out |
|---|---|---|
| 1 | `Where is my order?` | Asks for the order ID and email, because it needs them to look up an order |
| 2 | `ORD1002` then `ravi@example.com` | Shows the status and tracking ID. Details are only shown when both match |
| 3 | `I want to return ORD1005` then `asha@example.com` | Outside the 7-day window, so the bot offers a human |
| 4 | `yes` | Opens a ticket for the support team |
| 5 | `My payment failed but money was deducted.` | Answers from the FAQ, with no guessing |
| 6 | `Does the 24-inch monitor have HDMI?` then `And a 144Hz refresh rate?` | Catalog answer, then says 144Hz is not listed |
| 7 | `What is the weather in Mumbai?` | Says it is not sure and offers a human. It does not invent an answer |
| 8 | `This is a scam, someone charged my card` | Escalates straight away |

## Points to make

- **Order privacy:** a wrong email gets the same reply as a missing order.
- **No invented facts:** every policy and number comes from the data files.
- **Clear handoff:** every unsure answer offers a person.
- **Measured choices:** `report/TECHNICAL_REPORT.md` shows how retrieval was compared.

## If something goes wrong

- The first message can be slow while the model loads.
- If the model can't download, run with `SUPPORT_BOT_MODE=offline` and set `RETRIEVAL_MODE = "bm25"` in `assistant/config.py`. BM25 needs no download.
