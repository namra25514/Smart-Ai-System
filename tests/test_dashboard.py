"""Tests for dashboard analytics and its narrow database read helpers."""

from pathlib import Path
import tempfile
import unittest

from dashboard.metrics import summarize_requests
from database import db


class DashboardMetricTests(unittest.TestCase):
    def test_summarize_requests_counts_intents_and_escalations(self):
        records = [
            {"intents": ["billing", "technical"], "escalation_required": True},
            {"intents": ["general"], "escalation_required": False},
            {"intents": [], "escalation_required": None},
        ]

        self.assertEqual(
            summarize_requests(records),
            {
                "total_queries": 3,
                "billing_queries": 1,
                "technical_queries": 1,
                "general_queries": 1,
                "escalations": 1,
            },
        )

    def test_malformed_intents_do_not_break_session_summary(self):
        self.assertEqual(
            summarize_requests([{"intents": "billing", "escalation_required": False}]),
            {
                "total_queries": 1,
                "billing_queries": 0,
                "technical_queries": 0,
                "general_queries": 0,
                "escalations": 0,
            },
        )


class DashboardDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_folder.cleanup)
        self.database_path = Path(self.temporary_folder.name) / "dashboard_test.db"
        db.initialize_database(self.database_path)

    def test_customer_selector_receives_demo_records_without_email(self):
        customers = db.list_customers(self.database_path)

        self.assertEqual([row["customer_id"] for row in customers], [
            "CUST-001", "CUST-002", "CUST-003"
        ])
        self.assertTrue(all("email" not in customer for customer in customers))

    def test_pending_review_metric_reads_sqlite_status(self):
        self.assertEqual(db.count_pending_refund_requests(self.database_path), 0)
        db.create_refund_request(
            self.database_path,
            "CUST-001",
            "PAY-1001",
            "Fictional demo review request",
        )

        self.assertEqual(db.count_pending_refund_requests(self.database_path), 1)


if __name__ == "__main__":
    unittest.main()
