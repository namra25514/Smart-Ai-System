"""Billing support for fictional customers and SQLite payment records."""

from pathlib import Path

from database import db


PAYMENT_STATUS_EXPLANATIONS = {
    "paid": "Payment completed successfully.",
    "completed": "Payment completed successfully.",
    "successful": "Payment completed successfully.",
    "pending": "Payment is awaiting confirmation.",
    "failed": "Payment was not completed.",
}


class BillingAgent:
    """Look up billing records and create review requests, never refunds."""

    def __init__(self, db_path: str | Path | None = None):
        if db_path is None:
            project_folder = Path(__file__).resolve().parent.parent
            db_path = project_folder / "database" / "smartsupport.db"

        self.db_path = Path(db_path)
        # Initialization creates fictional sample data when it is not present.
        db.initialize_database(self.db_path, seed_demo_data=True)

    def get_subscription_info(self, customer_id: str) -> dict[str, object]:
        """Return the subscription fields for one customer, without their email."""
        try:
            customer = db.get_customer(self.db_path, customer_id)
        except ValueError:
            return self._invalid_customer_id()

        if customer is None:
            return self._customer_not_found()

        return {
            "status": "ok",
            "customer_id": customer["customer_id"],
            "subscription_plan": customer["subscription_plan"],
            "account_status": customer["account_status"],
            "explanation": "Subscription information was found for this customer ID.",
        }

    def get_payment_history(self, customer_id: str) -> dict[str, object]:
        """Return the payment history associated with the supplied customer ID."""
        try:
            customer = db.get_customer(self.db_path, customer_id)
            if customer is None:
                return self._customer_not_found()

            records = db.get_payments_for_customer(self.db_path, customer_id)
        except ValueError:
            return self._invalid_customer_id()

        # Return only billing fields needed by a support conversation.
        payments = [
            {
                "payment_id": record["payment_id"],
                "amount": record["amount"],
                "payment_date": record["payment_date"],
                "payment_status": record["payment_status"],
                "status_explanation": self._explain_payment_status(record["payment_status"]),
            }
            for record in records
        ]
        return {
            "status": "ok",
            "customer_id": customer["customer_id"],
            "payments": payments,
            "explanation": f"Found {len(payments)} payment record(s) for this customer.",
        }

    def detect_duplicate_payments(
        self, customer_id: str, payment_id: str
    ) -> dict[str, object]:
        """Flag same-amount successful payments made within ten minutes."""
        try:
            customer = db.get_customer(self.db_path, customer_id)
        except ValueError:
            return self._invalid_customer_id()

        if customer is None:
            return self._customer_not_found()

        try:
            duplicates = db.find_duplicate_payments(self.db_path, customer_id, payment_id)
        except ValueError:
            return self._invalid_payment_id()

        # None means the selected payment is absent or belongs to someone else.
        if duplicates is None:
            return self._invalid_payment_id()

        if duplicates:
            return {
                "status": "possible_duplicate",
                "payment_id": payment_id,
                "possible_duplicates": [
                    {
                        "payment_id": payment["payment_id"],
                        "amount": payment["amount"],
                        "payment_date": payment["payment_date"],
                        "payment_status": payment["payment_status"],
                    }
                    for payment in duplicates
                ],
                "explanation": (
                    "Found another successful payment for the same amount within ten minutes. "
                    "This is only a possible duplicate and may need human review."
                ),
            }

        return {
            "status": "no_duplicate_found",
            "payment_id": payment_id,
            "possible_duplicates": [],
            "explanation": "No matching successful payment was found within ten minutes.",
        }

    def create_refund_review_request(
        self, customer_id: str, payment_id: str, reason: str
    ) -> dict[str, object]:
        """Record a review request; no payment or refund action is performed."""
        try:
            customer = db.get_customer(self.db_path, customer_id)
        except ValueError:
            return self._invalid_customer_id()

        if customer is None:
            return self._customer_not_found()

        try:
            request = db.create_refund_request(self.db_path, customer_id, payment_id, reason)
        except ValueError as error:
            if "reason" in str(error):
                return {
                    "status": "invalid_reason",
                    "request_id": None,
                    "request_status": None,
                    "explanation": "Enter a reason of 1 to 500 characters for review.",
                }
            return self._invalid_payment_id()

        # The database query is restricted to this customer and payment pair.
        if request is None:
            return self._invalid_payment_id()

        return {
            "status": "request_created",
            "request_id": request["request_id"],
            "customer_id": request["customer_id"],
            "payment_id": request["payment_id"],
            "request_status": "pending_review",
            "explanation": (
                "A refund-review request was created. No refund has been issued; "
                "the request is waiting for human review."
            ),
        }

    @staticmethod
    def _explain_payment_status(payment_status: str) -> str:
        """Turn a database status into a clear customer-facing sentence."""
        status = payment_status.lower()
        return PAYMENT_STATUS_EXPLANATIONS.get(status, "Payment status is recorded as " + status + ".")

    @staticmethod
    def _invalid_customer_id() -> dict[str, object]:
        return {
            "status": "invalid_customer_id",
            "explanation": "The customer ID format is invalid.",
        }

    @staticmethod
    def _customer_not_found() -> dict[str, object]:
        return {
            "status": "customer_not_found",
            "explanation": "No customer record was found for that customer ID.",
        }

    @staticmethod
    def _invalid_payment_id() -> dict[str, object]:
        # Use one message for missing and other-customer payments to avoid leaking records.
        return {
            "status": "invalid_payment_id",
            "explanation": "That payment was not found for this customer.",
        }
