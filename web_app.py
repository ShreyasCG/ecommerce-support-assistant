"""Browser chat for the support assistant. No extra packages needed.

Run:   python3 web_app.py
Open:  http://127.0.0.1:8000

Each browser tab gets its own session, so order details and pending questions
stay separate between customers.
"""
from __future__ import annotations

import json
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from assistant import SupportAssistant

HOST, PORT = "127.0.0.1", 8000
MAX_MESSAGE_CHARS = 1000

_sessions: dict[str, SupportAssistant] = {}


def chat(session_id: str, message: str) -> dict:
    """Send one message in a session and return a JSON-friendly reply."""
    if not session_id or len(session_id) > 64:
        session_id = uuid.uuid4().hex
    bot = _sessions.get(session_id)
    if bot is None:
        bot = _sessions[session_id] = SupportAssistant()
    reply = bot.reply(message[:MAX_MESSAGE_CHARS])
    return {
        "session": session_id,
        "text": reply.text,
        "intent": reply.intent,
        "escalated": reply.escalated,
        "ticket_id": reply.ticket_id,
        "needs_info": reply.needs_info,
    }


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Support assistant</title>
<style>
  body { font-family: Calibri, Arial, sans-serif; background: #f4f6fb; margin: 0; color: #1f2333; }
  header { background: #1e2761; color: #fff; padding: 18px 24px; }
  header h1 { font-family: Cambria, Georgia, serif; font-size: 22px; margin: 0 0 4px; }
  header p { margin: 0; color: #cadcfc; font-size: 14px; }
  #chat { max-width: 760px; margin: 20px auto; background: #fff; border-radius: 12px;
          box-shadow: 0 2px 10px rgba(30,39,97,.08); padding: 20px; height: 62vh; overflow-y: auto; }
  .msg { margin: 10px 0; display: flex; }
  .msg.user { justify-content: flex-end; }
  .bubble { max-width: 80%; padding: 10px 14px; border-radius: 12px; font-size: 16px; line-height: 1.4;
            white-space: pre-wrap; }
  .user .bubble { background: #eef3fb; }
  .bot .bubble { background: #1e2761; color: #fff; }
  .tag { font-size: 12px; color: #5a6378; margin-top: 4px; }
  form { max-width: 760px; margin: 0 auto; display: flex; gap: 10px; padding: 0 20px 20px; }
  input { flex: 1; font-size: 16px; padding: 12px; border: 1px solid #cdd5e4; border-radius: 8px; }
  button { font-size: 16px; padding: 12px 20px; background: #1e2761; color: #fff; border: 0;
           border-radius: 8px; cursor: pointer; }
  button:disabled { opacity: .5; }
  .hint { max-width: 760px; margin: 0 auto; padding: 0 20px; font-size: 13px; color: #5a6378; }
</style>
</head>
<body>
<header>
  <h1>E-commerce support assistant</h1>
  <p>Demo orders: ORD1001 asha@example.com · ORD1002 ravi@example.com · ORD1003 meera@example.com</p>
</header>
<div id="chat"></div>
<form id="form">
  <input id="box" autocomplete="off" placeholder="Ask about an order, a return, a payment..." maxlength="1000">
  <button id="send">Send</button>
</form>
<p class="hint">Synthetic data. Replies come from the project's rule-based assistant, not a live store.</p>
<script>
const chat = document.getElementById('chat');
const box = document.getElementById('box');
const send = document.getElementById('send');
let session = localStorage.getItem('support-session') || '';

function add(who, text, tag) {
  const row = document.createElement('div');
  row.className = 'msg ' + who;
  const wrap = document.createElement('div');
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.textContent = text.replace(/\\*\\*/g, '');
  wrap.appendChild(bubble);
  if (tag) {
    const t = document.createElement('div');
    t.className = 'tag';
    t.textContent = tag;
    wrap.appendChild(t);
  }
  row.appendChild(wrap);
  chat.appendChild(row);
  chat.scrollTop = chat.scrollHeight;
}

async function ask(message) {
  send.disabled = true;
  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({session, message})
    });
    const data = await res.json();
    session = data.session;
    localStorage.setItem('support-session', session);
    const tag = data.escalated ? 'Escalated to a human agent, ticket ' + data.ticket_id
              : 'Intent: ' + data.intent;
    add('bot', data.text, tag);
  } catch (e) {
    add('bot', 'Sorry, something went wrong. Please try again.');
  } finally {
    send.disabled = false;
    box.focus();
  }
}

document.getElementById('form').addEventListener('submit', (e) => {
  e.preventDefault();
  const message = box.value.trim();
  if (!message) return;
  add('user', message);
  box.value = '';
  ask(message);
});

add('bot', 'Hi! I can help with order status, returns, refunds, shipping, payments, warranty and product specs.');
box.focus();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (name required by http.server)
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        else:
            self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/api/chat":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 8192)
            payload = json.loads(self.rfile.read(length) or b"{}")
            message = str(payload.get("message", ""))
            result = chat(str(payload.get("session", "")), message)
        except (ValueError, TypeError):
            self._send(400, b'{"error": "bad request"}', "application/json")
            return
        self._send(200, json.dumps(result).encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:  # keep the terminal quiet
        return


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Support assistant running at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
