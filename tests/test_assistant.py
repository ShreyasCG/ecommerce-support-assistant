"""Tests for the support assistant. Run:  python -m unittest discover -s tests -v"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assistant import SupportAssistant  # noqa: E402
from assistant.config import FAQ_PATH, ORDERS_PATH, POLICY_PATH, PRODUCTS_PATH  # noqa: E402
from assistant.intents import classify, extract_email, extract_order_id  # noqa: E402
from assistant.knowledge import KnowledgeBase  # noqa: E402
from assistant.responder import OfflineResponder  # noqa: E402
from assistant.tools import OrderService, ProductCatalog  # noqa: E402

TODAY = date(2026, 12, 28)  # fixed date so the return-window tests are repeatable


class IntentTests(unittest.TestCase):
    def test_intents(self):
        catalog = ProductCatalog(PRODUCTS_PATH)
        cases = {
            "Where is my order?": "order_status",
            "How do I return a product?": "return_process",
            "I want to return ORD1001": "return_request",
            "My payment failed but money was deducted.": "payment_failure",
            "Where is my refund?": "refund_status",
            "Do you charge for shipping?": "shipping_charges",
            "How do I contact customer support?": "contact_support",
            "Does the 24-inch monitor have HDMI?": "product_spec_query",
            "I want to talk to a human": "human_handoff",
            "What is the weather today?": "out_of_scope",
            "hi": "greeting",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify(text, catalog), expected)

    def test_order_id_and_email_extraction(self):
        self.assertEqual(extract_order_id("status of ord-1002 please"), "ORD1002")
        self.assertEqual(extract_order_id("my order number is 1003"), "ORD1003")
        self.assertIsNone(extract_order_id("call me on 9876543210"))
        self.assertEqual(extract_email("it's Asha@Example.com"), "asha@example.com")


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.kb = KnowledgeBase.from_files(FAQ_PATH, POLICY_PATH)

    def test_faq_and_policy_passages_load(self):
        pids = [p.pid for p in self.kb.passages]
        self.assertIn("faq:Q4.3", pids)
        self.assertTrue(any(pid.startswith("policy:") for pid in pids))

    def test_contact_question_finds_support_email(self):
        top, _ = self.kb.search("How do I contact customer support?", top_k=1)[0]
        self.assertIn("support@example.com", top.answer)


class OrderToolTests(unittest.TestCase):
    def setUp(self):
        self.svc = OrderService(ORDERS_PATH, today=TODAY)

    def test_return_allowed_inside_window(self):
        self.assertTrue(self.svc.create_return_request("ORD1001", "asha@example.com")["ok"])

    def test_return_refused_after_window(self):
        res = self.svc.create_return_request("ORD1005", "asha@example.com")
        self.assertEqual(res["reason"], "window_expired")

    def test_return_refused_before_delivery(self):
        res = self.svc.create_return_request("ORD1003", "meera@example.com")
        self.assertEqual(res["reason"], "not_delivered")

    def test_duplicate_return_is_refused(self):
        self.svc.create_return_request("ORD1001", "asha@example.com")
        res = self.svc.create_return_request("ORD1001", "asha@example.com")
        self.assertEqual(res["reason"], "already_requested")

    def test_wrong_email_looks_like_missing_order(self):
        self.assertFalse(self.svc.get_order_status("ORD1001", "someone@example.com")["found"])
        self.assertFalse(self.svc.get_order_status("ORD9999", "asha@example.com")["found"])


class ProductTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ProductCatalog(PRODUCTS_PATH)

    def test_finds_monitor(self):
        self.assertEqual(self.catalog.find("does the 24-inch monitor have hdmi")["id"], "P1006")

    def test_feature_in_catalog_is_supported(self):
        text = "does the 24-inch monitor have hdmi"
        check = self.catalog.check_features(self.catalog.find(text), text)
        self.assertEqual(check["missing"], [])
        self.assertIn("hdmi", check["supported"])

    def test_feature_not_in_catalog_is_reported_missing(self):
        text = "are the over-ear headphones wireless"
        check = self.catalog.check_features(self.catalog.find(text), text)
        self.assertIn("wireless", check["missing"])


class AssistantFlowTests(unittest.TestCase):
    def setUp(self):
        self.bot = SupportAssistant(
            responder=OfflineResponder(),
            orders=OrderService(ORDERS_PATH, today=TODAY),
            log=False,
        )

    def test_asks_for_missing_details_then_answers(self):
        first = self.bot.reply("Where is my order?")
        self.assertTrue(first.needs_info)
        second = self.bot.reply("ORD1002")
        self.assertTrue(second.needs_info)  # still needs the email
        third = self.bot.reply("ravi@example.com")
        self.assertEqual(third.intent, "order_status")
        self.assertIn("Shipped", third.text)

    def test_wrong_email_gets_generic_not_found(self):
        self.bot.reply("Where is my order ORD1002?")
        reply = self.bot.reply("hacker@example.com")
        self.assertIn("couldn't find an order", reply.text)
        self.assertNotIn("Shipped", reply.text)

    def test_return_inside_window_registers_return(self):
        self.bot.reply("I want to return ORD1001")
        reply = self.bot.reply("asha@example.com")
        self.assertIn("registered", reply.text)
        self.assertEqual(reply.tools, ["create_return_request"])

    def test_payment_failure_uses_faq(self):
        reply = self.bot.reply("My payment failed but money was deducted.")
        self.assertEqual(reply.intent, "payment_failure")
        self.assertTrue(any(s.startswith(("faq:Q4.3", "policy:Payment")) for s in reply.sources))

    def test_human_request_escalates_with_ticket(self):
        reply = self.bot.reply("I want to speak to a human agent")
        self.assertTrue(reply.escalated)
        self.assertTrue(reply.ticket_id.startswith("TKT-"))

    def test_unknown_question_offers_handoff_then_yes_escalates(self):
        reply = self.bot.reply("What is the capital of France?")
        self.assertEqual(reply.intent, "out_of_scope")
        self.assertFalse(reply.escalated)
        self.assertTrue(self.bot.reply("yes").escalated)

    def test_off_topic_question_is_not_answered_from_faq(self):
        reply = self.bot.reply("What's the weather in Mumbai?")
        self.assertIn("not sure I can answer", reply.text)
        self.assertNotIn("Delays", reply.text)
        self.assertEqual(reply.sources, [])

    def test_product_follow_up_remembers_product(self):
        self.bot.reply("Does the 24-inch monitor have HDMI?")
        reply = self.bot.reply("And does it have a refresh rate of 144Hz?")
        self.assertIn("doesn't mention", reply.text)
        self.assertIn("P1006", reply.text)


class VectorRetrievalTests(unittest.TestCase):
    def test_lsa_dense_mode_finds_contact_faq(self):
        kb = KnowledgeBase.from_files(FAQ_PATH, POLICY_PATH, mode="dense", embedder="lsa")
        top, _score = kb.search("How can I contact customer support?", top_k=1)[0]
        self.assertEqual(top.pid, "faq:Q6.2")

    def test_vector_store_save_and_load(self):
        import tempfile
        from assistant.vectors import VectorStore
        kb = KnowledgeBase.from_files(FAQ_PATH, POLICY_PATH, mode="dense", embedder="lsa")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "index.npz"
            kb.store.save(path)
            loaded = VectorStore.load(path)
        self.assertEqual(loaded.ids, kb.store.ids)
        self.assertTrue((loaded.vectors == kb.store.vectors).all())

    def test_bm25_default_keeps_off_topic_questions_unanswered(self):
        kb = KnowledgeBase.from_files(FAQ_PATH, POLICY_PATH, mode="bm25")
        for question in ["What is the weather in Mumbai today?", "Can you write me a poem about cats?"]:
            hits = kb.search(question, top_k=1)
            self.assertFalse(hits and kb.is_confident(question, *hits[0]), question)

    def test_wordvec_embedder_when_spacy_installed(self):
        try:
            import spacy  # noqa: F401
            spacy.load("en_core_web_md")
        except Exception:
            self.skipTest("spaCy or en_core_web_md not installed")
        from assistant.vectors import WordVectorEmbedder
        emb = WordVectorEmbedder()
        a, b, c = emb.embed(["courier", "delivery", "warranty"])
        self.assertGreater(float(a @ b), float(a @ c))


class WebChatTests(unittest.TestCase):
    def test_session_keeps_order_details_between_messages(self):
        import web_app
        sid = "test-session-1"
        first = web_app.chat(sid, "Where is my order?")
        self.assertTrue(first["needs_info"])
        second = web_app.chat(first["session"], "ORD1002 ravi@example.com")
        self.assertIn("Shipped", second["text"])

    def test_new_session_is_created_when_missing(self):
        import web_app
        result = web_app.chat("", "hi")
        self.assertTrue(result["session"])
        self.assertEqual(result["intent"], "greeting")

    def test_page_is_served(self):
        import web_app
        self.assertIn("E-commerce support assistant", web_app.PAGE)


if __name__ == "__main__":
    unittest.main()
