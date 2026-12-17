"""Unit tests for the deterministic Response Agent."""

import unittest

from agents.response import ResponseAgent


class ResponseAgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = ResponseAgent()

    def test_technical_only_response(self):
        response = self.agent.compose_response(
            "My application crashes.",
            ["technical"],
            {"technical": {"status": "answered", "answer": "Try restarting the application."}},
        )

        self.assertIn("Technical support:", response)
        self.assertIn("Try restarting the application.", response)

    def test_billing_only_response(self):
        billing_result = "Payment PAY-1001 was successful. No duplicate was found."

        response = self.agent.compose_response(
            "Was I charged?", ["billing"], {"billing": billing_result}
        )

        self.assertIn("Billing support:", response)
        self.assertIn(billing_result, response)

    def test_general_only_response(self):
        response = self.agent.compose_response(
            "What plans are available?",
            ["general"],
            {"general": {"status": "answered", "answer": "The demo has Basic and Plus plans."}},
        )

        self.assertIn("General support:", response)
        self.assertIn("Basic and Plus plans", response)

    def test_combines_billing_and_technical_findings(self):
        response = self.agent.compose_response(
            "My subscription was charged twice and my application crashes.",
            ["billing", "technical"],
            {
                "technical": "Try restarting the application and checking for updates.",
                "billing": (
                    "Two matching successful payments were found. "
                    "A refund review request was created with pending_review status."
                ),
            },
        )

        self.assertLess(response.index("Billing support:"), response.index("Technical support:"))
        self.assertIn("Two matching successful payments were found", response)
        self.assertIn("pending_review", response)
        self.assertIn("restarting the application", response)

    def test_human_escalation_is_clearly_stated(self):
        response = self.agent.compose_response(
            "Please connect me to a person.",
            ["general"],
            {"general": {"status": "answered", "answer": "The demo contact is listed in the FAQ."}},
            escalation_required=True,
        )

        self.assertIn("Your request requires human support.", response)

    def test_unknown_specialist_result_mentions_human_support(self):
        response = self.agent.compose_response(
            "How do I export audit logs?",
            ["technical"],
            {
                "technical": {
                    "status": "no_match",
                    "answer": "I couldn't find that information in the FAQ.",
                }
            },
        )

        self.assertIn("couldn't find that information", response)
        self.assertIn("human support", response.lower())

    def test_empty_specialist_results_use_a_safe_fallback(self):
        response = self.agent.compose_response("Please help.", [], {})

        self.assertIn("no specialist findings", response.lower())
        self.assertIn("human support", response.lower())

    def test_response_does_not_invent_missing_information(self):
        response = self.agent.compose_response(
            "My subscription was charged twice and my app crashes.",
            ["billing", "technical"],
            {
                "billing": {"status": "ok", "explanation": "Payment PAY-1001 was successful."},
                "technical": {"status": "answered", "answer": "Try restarting the application."},
            },
        )

        self.assertIn("Payment PAY-1001 was successful.", response)
        self.assertIn("Try restarting the application.", response)
        self.assertNotIn("refund", response.lower())
        self.assertNotIn("resolved", response.lower())

    def test_duplicate_information_is_only_included_once(self):
        repeated_sentence = "Check that your internet connection is stable."
        response = self.agent.compose_response(
            "The app will not connect.",
            ["technical", "general"],
            {
                "technical": repeated_sentence,
                "general": repeated_sentence,
            },
        )

        self.assertEqual(response.count(repeated_sentence), 1)


if __name__ == "__main__":
    unittest.main()
