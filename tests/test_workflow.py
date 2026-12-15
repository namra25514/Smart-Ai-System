"""Integration tests for the LangGraph support workflow."""

from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import Mock

from agents.billing import BillingAgent
from agents.technical_support import TechnicalSupportAgent
from workflow.graph import create_support_workflow, run_support_workflow


class WorkflowIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_folder.cleanup)
        self.database_path = Path(self.temporary_folder.name) / "workflow_test.db"
        self.workflow = create_support_workflow(billing_db_path=self.database_path)

    def run_message(self, message, customer_id=None, workflow=None):
        return run_support_workflow(workflow or self.workflow, message, customer_id)

    def test_technical_only_query(self):
        state = self.run_message("My application keeps crashing.")

        self.assertEqual(state["intents"], ["technical"])
        self.assertEqual(state["technical_result"]["faq_id"], "TECH-001")
        self.assertIn("restart", state["final_response"].lower())

    def test_billing_only_query(self):
        state = self.run_message("I was charged twice for my subscription.", "CUST-001")

        self.assertEqual(state["intents"], ["billing"])
        self.assertEqual(state["billing_result"]["status"], "possible_duplicate")
        self.assertIn("possible duplicate", state["final_response"].lower())

    def test_general_only_query(self):
        state = self.run_message("What subscription plans are available?")

        self.assertEqual(state["intents"], ["general"])
        self.assertEqual(state["general_result"]["faq_id"], "GEN-001")
        self.assertIn("Basic", state["final_response"])

    def test_technical_and_billing_query_runs_both_agents(self):
        state = self.run_message(
            "My subscription was charged twice and now my application crashes.",
            "CUST-001",
        )

        self.assertEqual(state["intents"], ["billing", "technical"])
        self.assertEqual(state["billing_result"]["status"], "possible_duplicate")
        self.assertEqual(state["technical_result"]["faq_id"], "TECH-001")
        self.assertIn("possible duplicate", state["final_response"].lower())
        self.assertIn("restart", state["final_response"].lower())

    def test_human_escalation_reaches_final_response(self):
        state = self.run_message("I want to speak to a manager.")

        self.assertTrue(state["escalation_required"])
        self.assertIn("requires human support", state["final_response"].lower())

    def test_unknown_query_uses_general_fallback(self):
        state = self.run_message("What is the weather like on Mars?")

        self.assertEqual(state["intents"], ["general"])
        self.assertEqual(state["general_result"]["status"], "no_match")
        self.assertIn("human support", state["final_response"].lower())

    def test_missing_billing_customer_id_skips_database_access(self):
        billing_agent = Mock(spec=BillingAgent)
        database_path = Path(self.temporary_folder.name) / "must_not_be_created.db"
        workflow = create_support_workflow(
            billing_agent=billing_agent,
            billing_db_path=database_path,
        )

        state = self.run_message(
            "Can you check CUST-001 payment?", workflow=workflow
        )

        self.assertEqual(state["billing_result"]["status"], "no_customer_context")
        self.assertFalse(database_path.exists())
        billing_agent.get_payment_history.assert_not_called()
        billing_agent.get_subscription_info.assert_not_called()

    def test_specialist_failure_preserves_other_results_and_hides_exception(self):
        class FailingTechnicalAgent:
            def answer_query(self, query):
                raise RuntimeError("private stack detail")

        workflow = create_support_workflow(
            technical_agent=FailingTechnicalAgent(),
            billing_db_path=self.database_path,
        )
        state = self.run_message(
            "My subscription was charged twice and my application crashes.",
            "CUST-001",
            workflow,
        )

        self.assertEqual(state["billing_result"]["status"], "possible_duplicate")
        self.assertEqual(state["technical_result"]["status"], "error")
        self.assertIn("possible duplicate", state["final_response"].lower())
        self.assertIn("temporarily unavailable", state["final_response"].lower())
        self.assertIn("technical_support: RuntimeError", state["errors"])
        self.assertNotIn("private stack detail", state["final_response"])

    def test_parallel_results_reach_response_agent(self):
        parallel_barrier = Barrier(2)

        class ParallelTechnicalAgent:
            def answer_query(self, query):
                parallel_barrier.wait(timeout=5)
                return {"status": "answered", "answer": "Technical result reached response."}

        class ParallelBillingAgent:
            def get_payment_history(self, customer_id):
                parallel_barrier.wait(timeout=5)
                return {"status": "ok", "payments": [], "explanation": "Billing history searched."}

        class RecordingResponseAgent:
            def __init__(self):
                self.received_results = None

            def compose_response(
                self, original_message, detected_intents, specialist_results,
                escalation_required,
            ):
                self.received_results = specialist_results
                return "Response agent received both specialist results."

        responder = RecordingResponseAgent()
        workflow = create_support_workflow(
            technical_agent=ParallelTechnicalAgent(),
            billing_agent=ParallelBillingAgent(),
            response_agent=responder,
        )
        state = self.run_message(
            "My app crashes and I was charged twice.", "CUST-001", workflow
        )

        self.assertIn("technical", responder.received_results)
        self.assertIn("billing", responder.received_results)
        self.assertIn(
            "Technical result reached response.",
            responder.received_results["technical"]["answer"],
        )
        self.assertIn(
            "Billing history searched.",
            responder.received_results["billing"]["explanation"],
        )
        self.assertIn("Response agent received both", state["final_response"])
        self.assertEqual(
            {"classifier: completed", "technical_support: answered", "billing: no_duplicate_found"},
            set(state["agent_activity"][:3]),
        )


if __name__ == "__main__":
    unittest.main()
