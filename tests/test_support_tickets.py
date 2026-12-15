"""Tests for escalation ticket creation and demo-admin resolution."""

from pathlib import Path
import re
import tempfile
import unittest

from database import db
from workflow.graph import create_support_workflow, run_support_workflow


class SupportTicketTests(unittest.TestCase):
    def setUp(self):
        self.temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_folder.cleanup)
        self.database_path = Path(self.temporary_folder.name) / "tickets_test.db"
        self.workflow = create_support_workflow(billing_db_path=self.database_path)

    def make_escalation(self, customer_id="CUST-001", request_id=None, message=None):
        return run_support_workflow(
            self.workflow,
            message or "I want to speak to a human about my account.",
            customer_id=customer_id,
            request_id=request_id,
        )

    def test_escalation_creates_open_ticket_and_shows_it_in_customer_response(self):
        message = "I want to speak to a human about my account."
        state = self.make_escalation(message=message)
        ticket = state["ticket_result"]

        self.assertEqual(state["escalation_required"], True)
        self.assertTrue(re.fullmatch(r"TKT-[0-9A-F]{32}", ticket["ticket_id"]))
        self.assertEqual(ticket["ticket_status"], "Open")
        self.assertEqual(ticket["priority"], "Normal")
        self.assertIn(ticket["ticket_id"], state["final_response"])
        self.assertIn("Status: Open", state["final_response"])
        self.assertIn("No human reply is recorded", state["final_response"])

        saved = db.get_support_ticket_for_customer(
            self.database_path, "CUST-001", ticket["ticket_id"]
        )
        self.assertEqual(saved["original_message"], message)
        self.assertTrue(saved["created_at"])

    def test_human_support_wording_used_in_chat_creates_a_ticket(self):
        state = self.make_escalation(message="I want to speak to human support.")

        self.assertTrue(state["escalation_required"])
        self.assertTrue(state["ticket_result"]["ticket_id"].startswith("TKT-"))

    def test_ticket_ids_are_unique_for_separate_escalation_requests(self):
        first = self.make_escalation(request_id="request-1")
        second = self.make_escalation(request_id="request-2")

        self.assertNotEqual(
            first["ticket_result"]["ticket_id"],
            second["ticket_result"]["ticket_id"],
        )
        self.assertEqual(len(db.list_support_tickets(self.database_path)), 2)

    def test_urgent_escalation_is_high_and_ordinary_escalation_is_normal(self):
        ordinary = self.make_escalation(request_id="ordinary-request")
        urgent = self.make_escalation(
            request_id="urgent-request",
            message="I want to speak to a manager immediately; my account was hacked.",
        )

        self.assertEqual(ordinary["ticket_result"]["priority"], "Normal")
        self.assertEqual(urgent["ticket_result"]["priority"], "High")

    def test_ticket_uses_selected_customer_not_id_written_in_message(self):
        state = self.make_escalation(
            customer_id="CUST-001",
            message="I want to speak to a human. Please inspect CUST-002.",
        )
        ticket_id = state["ticket_result"]["ticket_id"]
        selected_customer_tickets = db.list_support_tickets_for_customer(
            self.database_path, "CUST-001"
        )
        other_customer_tickets = db.list_support_tickets_for_customer(
            self.database_path, "CUST-002"
        )

        self.assertEqual([item["ticket_id"] for item in selected_customer_tickets], [ticket_id])
        self.assertEqual(other_customer_tickets, [])
        self.assertIsNone(
            db.get_support_ticket_for_customer(self.database_path, "CUST-002", ticket_id)
        )

    def test_repeated_workflow_state_reuses_the_existing_ticket(self):
        request_id = "same-escalation-request"
        first = self.make_escalation(request_id=request_id)
        # Re-invoke the graph with the returned state, as a rerender would reuse it.
        second = self.workflow.invoke(first)

        self.assertEqual(
            first["ticket_result"]["ticket_id"],
            second["ticket_result"]["ticket_id"],
        )
        self.assertEqual(len(db.list_support_tickets(self.database_path)), 1)

    def test_admin_can_mark_a_ticket_resolved(self):
        state = self.make_escalation()
        ticket_id = state["ticket_result"]["ticket_id"]

        resolved = db.resolve_support_ticket(self.database_path, ticket_id)

        self.assertEqual(resolved["status"], "Resolved")
        self.assertEqual(
            db.get_support_ticket_for_customer(
                self.database_path, "CUST-001", ticket_id
            )["status"],
            "Resolved",
        )

    def test_missing_customer_context_does_not_create_ticket(self):
        state = run_support_workflow(
            self.workflow,
            "I want to speak to a human.",
        )

        self.assertEqual(state["ticket_result"]["status"], "not_created")
        self.assertIn("could not be created", state["final_response"])
        self.assertFalse(self.database_path.exists())

    def test_reusing_request_key_for_another_customer_does_not_leak_ticket(self):
        request_id = "same-key-different-customer"
        first = self.make_escalation("CUST-001", request_id)
        second = self.make_escalation("CUST-002", request_id)

        self.assertEqual(second["ticket_result"]["status"], "not_created")
        self.assertNotIn(first["ticket_result"]["ticket_id"], second["final_response"])
        self.assertEqual(len(db.list_support_tickets(self.database_path)), 1)


if __name__ == "__main__":
    unittest.main()
