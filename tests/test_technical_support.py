"""Unit tests for the Technical Support Agent."""

import tempfile
import unittest
from pathlib import Path

from agents.technical_support import TechnicalSupportAgent


class TechnicalSupportAgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = TechnicalSupportAgent()

    def test_application_crashing_query(self):
        result = self.agent.answer_query("My application keeps crashing when I open it.")

        self.assertEqual(result["faq_id"], "TECH-001")
        self.assertEqual(result["status"], "answered")
        self.assertIn("restart", result["answer"].lower())
        self.assertGreater(result["confidence"], 0)

    def test_login_problem(self):
        result = self.agent.answer_query("I can't log in to my account.")

        self.assertEqual(result["faq_id"], "TECH-002")
        self.assertEqual(result["status"], "answered")

    def test_password_reset(self):
        result = self.agent.answer_query("How can I reset my password?")

        self.assertEqual(result["faq_id"], "TECH-003")
        self.assertIn("Forgot password", result["answer"])

    def test_otp_issue(self):
        result = self.agent.answer_query("My OTP is not arriving.")

        self.assertEqual(result["faq_id"], "TECH-005")
        self.assertEqual(result["status"], "answered")

    def test_network_problem(self):
        result = self.agent.answer_query("The app shows a network connection error.")

        self.assertEqual(result["faq_id"], "TECH-008")
        self.assertEqual(result["status"], "answered")

    def test_wifi_connected_but_websites_do_not_load(self):
        result = self.agent.answer_query("My Wi-Fi is connected, but I cannot access any websites. Please give me troubleshooting steps.")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["faq_id"], "TECH-011")
        self.assertIn("router", result["answer"].lower())

    def test_slow_computer_query(self):
        result = self.agent.answer_query("My computer is running very slowly. How can I improve its performance?")
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["faq_id"], "TECH-012")

    def test_unknown_technical_question_does_not_invent_an_answer(self):
        result = self.agent.answer_query("How do I export audit logs as a CSV file?")

        self.assertEqual(result["status"], "no_match")
        self.assertIsNone(result["faq_id"])
        self.assertIn("human support", result["answer"].lower())

    def test_empty_query(self):
        result = self.agent.answer_query("   ")

        self.assertEqual(result["status"], "empty_query")
        self.assertIsNone(result["faq_id"])

    def test_missing_knowledge_base_file(self):
        with tempfile.TemporaryDirectory() as temporary_folder:
            missing_file = Path(temporary_folder) / "missing_faq.json"
            agent = TechnicalSupportAgent(missing_file)

            result = agent.answer_query("The application is crashing.")

        self.assertEqual(result["status"], "knowledge_base_error")
        self.assertIsNone(result["faq_id"])
        self.assertIn("human support", result["answer"].lower())


if __name__ == "__main__":
    unittest.main()
