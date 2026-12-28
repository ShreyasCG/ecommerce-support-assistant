"""Chat with the support assistant in the terminal.

Run:  python app.py
Type 'quit' to exit.
"""
from __future__ import annotations

from assistant import SupportAssistant


def main() -> None:
    bot = SupportAssistant()
    print(f"Support assistant ready. Replies: {bot.responder.name}.")
    print("Tip: for order questions, share the order ID (e.g. ORD1001) and the email used for it.")
    print("Demo orders: ORD1001 asha@example.com | ORD1002 ravi@example.com | ORD1003 meera@example.com")
    print("Type 'quit' to exit.\n")

    while True:
        try:
            message = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if message.strip().lower() in {"quit", "exit"}:
            break
        reply = bot.reply(message)
        print(f"Bot: {reply.text}")
        if reply.escalated:
            print(f"     [escalated to a human agent, ticket {reply.ticket_id}]")
        print()


if __name__ == "__main__":
    main()
