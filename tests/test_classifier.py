"""Unit tests for the keyword-based Classifier Agent."""

import unittest

from agents.classifier import classify_message


class ClassifierAgentTests(unittest.TestCase):
    def test_technical_only_message(self):
        result = classify_message("My application keeps crashing and shows an error.")

        self.assertEqual(result["intents"], ["technical"])
        self.assertFalse(result["escalation_required"])

    def test_billing_only_message(self):
        result = classify_message("I was charged twice for my last payment.")

        self.assertEqual(result["intents"], ["billing"])
        self.assertFalse(result["escalation_required"])

    def test_general_only_message(self):
        result = classify_message("I have a question about my subscription plan.")

        self.assertEqual(result["intents"], ["general"])
        self.assertFalse(result["escalation_required"])

    def test_slow_computer_question_routes_to_technical(self):
        result = classify_message(
            "My computer is running very slowly. How can I improve its performance?"
        )

        self.assertIn("technical", result["intents"])

    def test_message_can_have_billing_and_technical_intents(self):
        message = "My subscription was charged twice and now my application crashes."

        result = classify_message(message)

        self.assertEqual(result["intents"], ["billing", "technical"])
        self.assertFalse(result["escalation_required"])

    def test_human_support_requests_trigger_escalation(self):
        escalation_messages = (
            "I want to talk to a human.",
            "Connect me to an agent.",
            "I want to speak to a manager.",
            "I am not satisfied with the support.",
        )

        for message in escalation_messages:
            with self.subTest(message=message):
                result = classify_message(message)
                self.assertTrue(result["escalation_required"])

    def test_escalation_matching_ignores_case_punctuation_and_extra_spaces(self):
        escalation_messages = (
            "CONNECT ME TO AN AGENT!!!",
            "I   want to talk,   to a human.",
            "I AM NOT SATISFIED, WITH THE SUPPORT!!",
        )

        for message in escalation_messages:
            with self.subTest(message=message):
                result = classify_message(message)
                self.assertTrue(result["escalation_required"])

    def test_escalation_is_independent_of_intent_detection(self):
        result = classify_message("Please connect me to an agent.")

        self.assertEqual(result["intents"], ["general"])
        self.assertTrue(result["escalation_required"])

    def test_unknown_message_falls_back_to_general(self):
        message = "What is the weather like today?"

        result = classify_message(message)

        self.assertEqual(result["intents"], ["general"])
        self.assertFalse(result["escalation_required"])
        self.assertEqual(result["original_message"], message)
        self.assertIn("fallback", result["explanation"])


if __name__ == "__main__":
    unittest.main()
