"""Unit tests for the Billing Agent using a temporary SQLite database."""

from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from agents.billing import BillingAgent
from database.db import get_connection, get_refund_request


class BillingAgentTests(unittest.TestCase):
    def setUp(self):
        self.temporary_folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_folder.cleanup)
        self.db_path = Path(self.temporary_folder.name) / "billing_test.db"
        self.agent = BillingAgent(self.db_path)

    def test_valid_customer_subscription_lookup(self):
        result = self.agent.get_subscription_info("CUST-001")

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["subscription_plan"], "Basic")
        self.assertNotIn("email", result)

    def test_invalid_customer_lookup(self):
        result = self.agent.get_subscription_info("CUST-999")

        self.assertEqual(result["status"], "customer_not_found")

    def test_payment_history_retrieval(self):
        result = self.agent.get_payment_history("CUST-001")

        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(result["payments"]), 3)
        self.assertTrue(all("payment_id" in payment for payment in result["payments"]))
        self.assertTrue(all("status_explanation" in payment for payment in result["payments"]))

    def test_duplicate_payment_detection(self):
        result = self.agent.detect_duplicate_payments("CUST-001", "PAY-1001")

        self.assertEqual(result["status"], "possible_duplicate")
        self.assertEqual(
            [payment["payment_id"] for payment in result["possible_duplicates"]],
            ["PAY-1002"],
        )

    def test_refund_review_request_creation(self):
        result = self.agent.create_refund_review_request(
            "CUST-001", "PAY-1001", "I do not recognize this demo charge."
        )

        self.assertEqual(result["status"], "request_created")
        self.assertGreater(result["request_id"], 0)
        self.assertIn("No refund has been issued", result["explanation"])

    def test_refund_request_remains_pending_review(self):
        result = self.agent.create_refund_review_request(
            "CUST-001", "PAY-1001", "Please review this fictional payment."
        )
        saved_request = get_refund_request(
            self.db_path, "CUST-001", result["request_id"]
        )

        self.assertEqual(result["request_status"], "pending_review")
        self.assertEqual(saved_request["request_status"], "pending_review")

    def test_customer_cannot_access_another_customers_records(self):
        history = self.agent.get_payment_history("CUST-002")
        attempted_payment = self.agent.detect_duplicate_payments("CUST-002", "PAY-1001")
        request = self.agent.create_refund_review_request(
            "CUST-001", "PAY-1001", "Review this payment."
        )
        other_customers_request = get_refund_request(
            self.db_path, "CUST-002", request["request_id"]
        )

        self.assertTrue(all(payment["payment_id"] != "PAY-1001" for payment in history["payments"]))
        self.assertEqual(attempted_payment["status"], "invalid_payment_id")
        self.assertIsNone(other_customers_request)

    def test_invalid_payment_id_handling(self):
        result = self.agent.create_refund_review_request(
            "CUST-001", "PAY-9999", "Please review this payment."
        )
        malformed_id = self.agent.detect_duplicate_payments("CUST-001", "not-a-payment-id")

        self.assertEqual(result["status"], "invalid_payment_id")
        self.assertEqual(malformed_id["status"], "invalid_payment_id")

    def test_database_initialization_creates_tables_demo_records_and_foreign_keys(self):
        # A sqlite3 connection's own context manager handles transactions but
        # does not close the connection, so use closing() for Windows cleanup.
        with closing(get_connection(self.db_path)) as connection:
            table_names = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            customer_count = connection.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            payment_count = connection.execute("SELECT COUNT(*) FROM payments").fetchone()[0]
            foreign_key_setting = connection.execute("PRAGMA foreign_keys").fetchone()[0]

        self.assertTrue({"customers", "payments", "refund_requests"}.issubset(table_names))
        self.assertGreaterEqual(customer_count, 3)
        self.assertGreater(payment_count, 3)
        self.assertEqual(foreign_key_setting, 1)


if __name__ == "__main__":
    unittest.main()
