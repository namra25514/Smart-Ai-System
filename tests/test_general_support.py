"""Unit tests for the General Support Agent."""

import tempfile
import unittest
from pathlib import Path

from agents.general_support import GeneralSupportAgent


class GeneralSupportAgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = GeneralSupportAgent()

    def test_subscription_plans_query(self):
        result = self.agent.answer_query("What subscription plans are available?")

        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["faq_id"], "GEN-001")
        self.assertIn("Basic", result["answer"])

    def test_upgrade_subscription_query(self):
        result = self.agent.answer_query("How can I upgrade my subscription?")

        self.assertEqual(result["faq_id"], "GEN-002")
        self.assertIn("Account Settings", result["answer"])

    def test_cancellation_policy_query(self):
        result = self.agent.answer_query("What is the cancellation policy?")

        self.assertEqual(result["faq_id"], "GEN-003")
        self.assertIn("fictional demo", result["answer"])

    def test_account_creation_query(self):
        result = self.agent.answer_query("How do I create an account?")

        self.assertEqual(result["faq_id"], "GEN-004")
        self.assertIn("Create Account", result["answer"])

    def test_supported_devices_query(self):
        result = self.agent.answer_query("Which devices are supported?")

        self.assertEqual(result["faq_id"], "GEN-005")

    def test_customer_support_contact_query(self):
        result = self.agent.answer_query("How do I contact customer support?")

        self.assertEqual(result["faq_id"], "GEN-006")
        self.assertIn(".example", result["answer"])

    def test_smartsupport_platform_services_query(self):
        result = self.agent.answer_query("What services does your customer support platform provide?")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["faq_id"], "GEN-011")
        self.assertIn("human escalation", result["answer"].lower())

    def test_human_support_request_information(self):
        result = self.agent.answer_query("How can I request help from a human support agent?")
        self.assertEqual(result["faq_id"], "GEN-012")

    def test_unknown_question_does_not_invent_an_answer(self):
        result = self.agent.answer_query("Does Northstar offer a public stock market listing?")

        self.assertEqual(result["status"], "no_match")
        self.assertIsNone(result["faq_id"])
        self.assertIn("human support", result["answer"].lower())

    def test_empty_query(self):
        result = self.agent.answer_query("   ")

        self.assertEqual(result["status"], "empty_query")
        self.assertIsNone(result["faq_id"])

    def test_missing_faq_file(self):
        with tempfile.TemporaryDirectory() as temporary_folder:
            missing_file = Path(temporary_folder) / "missing_general_faq.json"
            agent = GeneralSupportAgent(missing_file)

            result = agent.answer_query("What subscription plans are available?")

        self.assertEqual(result["status"], "knowledge_base_error")
        self.assertIsNone(result["faq_id"])
        self.assertIn("human support", result["answer"].lower())


if __name__ == "__main__":
    unittest.main()
