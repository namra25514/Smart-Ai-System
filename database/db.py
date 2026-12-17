"""SQLite functions for fictional SmartSupport billing records."""

from contextlib import closing
from pathlib import Path
import re
import sqlite3
import uuid


SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    email TEXT NOT NULL,
    subscription_plan TEXT NOT NULL,
    account_status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount >= 0),
    payment_date TEXT NOT NULL,
    payment_status TEXT NOT NULL,
    transaction_reference TEXT NOT NULL UNIQUE,
    UNIQUE (payment_id, customer_id),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS refund_requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id TEXT NOT NULL,
    payment_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    request_status TEXT NOT NULL DEFAULT 'pending_review'
        CHECK (request_status = 'pending_review'),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
    FOREIGN KEY (payment_id, customer_id)
        REFERENCES payments(payment_id, customer_id)
);

CREATE TABLE IF NOT EXISTS support_tickets (
    ticket_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    original_message TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('Normal', 'High')),
    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open', 'Resolved')),
    request_key TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);
"""


DEMO_CUSTOMERS = (
    ("CUST-001", "Alex Demo", "alex.demo@example.test", "Basic", "active"),
    ("CUST-002", "Jamie Sample", "jamie.sample@example.test", "Plus", "active"),
    ("CUST-003", "Taylor Fictional", "taylor.fictional@example.test", "Basic", "paused"),
)

DEMO_PAYMENTS = (
    # The first two rows intentionally represent a possible duplicate charge.
    ("PAY-1001", "CUST-001", 29.99, "2026-12-15T10:00:00Z", "paid", "DEMO-REF-1001"),
    ("PAY-1002", "CUST-001", 29.99, "2026-12-15T10:04:00Z", "paid", "DEMO-REF-1002"),
    ("PAY-1003", "CUST-001", 9.99, "2026-12-10T09:30:00Z", "failed", "DEMO-REF-1003"),
    ("PAY-2001", "CUST-002", 19.99, "2026-12-12T14:20:00Z", "paid", "DEMO-REF-2001"),
    ("PAY-2002", "CUST-002", 19.99, "2026-11-12T14:20:00Z", "paid", "DEMO-REF-2002"),
    ("PAY-2003", "CUST-002", 4.99, "2026-12-13T08:10:00Z", "pending", "DEMO-REF-2003"),
    ("PAY-3001", "CUST-003", 9.99, "2026-12-01T12:00:00Z", "paid", "DEMO-REF-3001"),
    ("PAY-3002", "CUST-003", 9.99, "2026-11-01T12:00:00Z", "paid", "DEMO-REF-3002"),
)


def _normalize_customer_id(customer_id: str) -> str:
    """Validate and normalize a demo customer ID before a query."""
    if not isinstance(customer_id, str):
        raise ValueError("customer_id must be text")

    normalized_id = customer_id.strip().upper()
    if not re.fullmatch(r"CUST-[0-9]{3}", normalized_id):
        raise ValueError("customer_id has an invalid format")
    return normalized_id


def _normalize_payment_id(payment_id: str) -> str:
    """Validate and normalize a demo payment ID before a query."""
    if not isinstance(payment_id, str):
        raise ValueError("payment_id must be text")

    normalized_id = payment_id.strip().upper()
    if not re.fullmatch(r"PAY-[0-9]{4}", normalized_id):
        raise ValueError("payment_id has an invalid format")
    return normalized_id


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with foreign-key checks enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(db_path: str | Path, seed_demo_data: bool = True) -> None:
    """Create the billing tables and optionally add fictional sample records."""
    with closing(get_connection(db_path)) as connection:
        connection.executescript(SCHEMA)

        if seed_demo_data:
            connection.executemany(
                """
                INSERT OR IGNORE INTO customers
                    (customer_id, customer_name, email, subscription_plan, account_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                DEMO_CUSTOMERS,
            )
            connection.executemany(
                """
                INSERT OR IGNORE INTO payments
                    (payment_id, customer_id, amount, payment_date, payment_status,
                     transaction_reference)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                DEMO_PAYMENTS,
            )
            connection.commit()


def get_customer(db_path: str | Path, customer_id: str) -> dict | None:
    """Find one customer by ID, returning no record when the ID is unknown."""
    customer_id = _normalize_customer_id(customer_id)
    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT customer_id, customer_name, email, subscription_plan, account_status
            FROM customers
            WHERE customer_id = ?
            """,
            (customer_id,),
        ).fetchone()
    return dict(row) if row else None


def list_customers(db_path: str | Path) -> list[dict]:
    """Return only the fictional customer fields needed by the demo selector."""
    with closing(get_connection(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT customer_id, customer_name, subscription_plan, account_status
            FROM customers
            ORDER BY customer_id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def count_pending_refund_requests(db_path: str | Path) -> int:
    """Count review requests waiting for a human; this never processes a refund."""
    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS request_count FROM refund_requests "
            "WHERE request_status = ?",
            ("pending_review",),
        ).fetchone()
    return int(row["request_count"])


def _normalize_ticket_id(ticket_id: str) -> str:
    """Validate a generated support ticket ID before database lookup or update."""
    if not isinstance(ticket_id, str):
        raise ValueError("ticket_id must be text")
    normalized_id = ticket_id.strip().upper()
    if not re.fullmatch(r"TKT-[0-9A-F]{32}", normalized_id):
        raise ValueError("ticket_id has an invalid format")
    return normalized_id


def create_support_ticket(
    db_path: str | Path,
    customer_id: str,
    original_message: str,
    priority: str,
    request_key: str,
) -> dict | None:
    """Create or return one ticket per workflow request key.

    Reusing a key for the same customer returns the existing ticket. Reusing
    another customer's key returns None, so ticket details are never disclosed.
    """
    customer_id = _normalize_customer_id(customer_id)
    if not isinstance(original_message, str) or not original_message.strip():
        raise ValueError("original_message must contain text")
    if len(original_message) > 2000:
        raise ValueError("original_message is too long")
    if not isinstance(priority, str) or priority not in {"Normal", "High"}:
        raise ValueError("priority must be Normal or High")
    if not isinstance(request_key, str) or not request_key.strip() or len(request_key) > 128:
        raise ValueError("request_key must contain 1 to 128 characters")

    request_key = request_key.strip()
    with closing(get_connection(db_path)) as connection:
        # Serialize the existence check and insert so simultaneous reruns using
        # the same request key cannot create two tickets.
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            """
            SELECT ticket_id, customer_id, original_message, priority, status, created_at
            FROM support_tickets
            WHERE request_key = ?
            """,
            (request_key,),
        ).fetchone()
        if existing is not None:
            if existing["customer_id"] != customer_id:
                connection.rollback()
                return None
            existing_ticket = dict(existing)
            connection.rollback()
            return existing_ticket

        customer = connection.execute(
            "SELECT customer_id FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if customer is None:
            connection.rollback()
            return None

        ticket_id = "TKT-" + uuid.uuid4().hex.upper()
        connection.execute(
            """
            INSERT INTO support_tickets
                (ticket_id, customer_id, original_message, priority, status, request_key)
            VALUES (?, ?, ?, ?, 'Open', ?)
            """,
            (ticket_id, customer_id, original_message, priority, request_key),
        )
        connection.commit()
        row = connection.execute(
            """
            SELECT ticket_id, customer_id, original_message, priority, status, created_at
            FROM support_tickets
            WHERE ticket_id = ? AND customer_id = ?
            """,
            (ticket_id, customer_id),
        ).fetchone()
    return dict(row) if row else None


def list_support_tickets(db_path: str | Path) -> list[dict]:
    """List tickets for the demo admin view, including fictional customer names."""
    with closing(get_connection(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT t.ticket_id, t.customer_id, c.customer_name,
                   t.original_message, t.priority, t.status, t.created_at
            FROM support_tickets AS t
            JOIN customers AS c ON c.customer_id = t.customer_id
            ORDER BY t.created_at DESC, t.ticket_id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def list_support_tickets_for_customer(
    db_path: str | Path, customer_id: str
) -> list[dict]:
    """List tickets belonging only to one validated customer ID."""
    customer_id = _normalize_customer_id(customer_id)
    with closing(get_connection(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT ticket_id, customer_id, original_message, priority, status, created_at
            FROM support_tickets
            WHERE customer_id = ?
            ORDER BY created_at DESC, ticket_id DESC
            """,
            (customer_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_support_ticket_for_customer(
    db_path: str | Path, customer_id: str, ticket_id: str
) -> dict | None:
    """Return ticket details only when both supplied IDs match the same record."""
    customer_id = _normalize_customer_id(customer_id)
    ticket_id = _normalize_ticket_id(ticket_id)
    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT ticket_id, customer_id, original_message, priority, status, created_at
            FROM support_tickets
            WHERE customer_id = ? AND ticket_id = ?
            """,
            (customer_id, ticket_id),
        ).fetchone()
    return dict(row) if row else None


def resolve_support_ticket(db_path: str | Path, ticket_id: str) -> dict | None:
    """Mark a ticket Resolved after an explicit admin action; never sends a reply."""
    ticket_id = _normalize_ticket_id(ticket_id)
    with closing(get_connection(db_path)) as connection:
        connection.execute(
            "UPDATE support_tickets SET status = ? WHERE ticket_id = ? AND status = ?",
            ("Resolved", ticket_id, "Open"),
        )
        connection.commit()
        row = connection.execute(
            """
            SELECT ticket_id, customer_id, original_message, priority, status, created_at
            FROM support_tickets
            WHERE ticket_id = ?
            """,
            (ticket_id,),
        ).fetchone()
    return dict(row) if row else None


def get_payments_for_customer(db_path: str | Path, customer_id: str) -> list[dict]:
    """Return payment history filtered to the requested customer ID."""
    customer_id = _normalize_customer_id(customer_id)
    with closing(get_connection(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT payment_id, customer_id, amount, payment_date, payment_status,
                   transaction_reference
            FROM payments
            WHERE customer_id = ?
            ORDER BY payment_date DESC, payment_id
            """,
            (customer_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_payment_for_customer(
    db_path: str | Path, customer_id: str, payment_id: str
) -> dict | None:
    """Return a payment only when it belongs to the supplied customer."""
    customer_id = _normalize_customer_id(customer_id)
    payment_id = _normalize_payment_id(payment_id)
    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT payment_id, customer_id, amount, payment_date, payment_status,
                   transaction_reference
            FROM payments
            WHERE customer_id = ? AND payment_id = ?
            """,
            (customer_id, payment_id),
        ).fetchone()
    return dict(row) if row else None


def find_duplicate_payments(
    db_path: str | Path, customer_id: str, payment_id: str, window_minutes: int = 10
) -> list[dict] | None:
    """Find same-customer paid payments of the same amount within ten minutes.

    Returns ``None`` if the selected payment does not belong to the customer.
    """
    customer_id = _normalize_customer_id(customer_id)
    payment_id = _normalize_payment_id(payment_id)
    if not isinstance(window_minutes, int) or window_minutes < 0:
        raise ValueError("window_minutes must be a non-negative integer")

    with closing(get_connection(db_path)) as connection:
        selected = connection.execute(
            """
            SELECT payment_id, amount, payment_date, payment_status
            FROM payments
            WHERE customer_id = ? AND payment_id = ?
            """,
            (customer_id, payment_id),
        ).fetchone()

        if selected is None:
            return None

        if selected["payment_status"].lower() not in {"paid", "completed", "successful"}:
            return []

        rows = connection.execute(
            """
            SELECT payment_id, amount, payment_date, payment_status
            FROM payments
            WHERE customer_id = ?
              AND payment_id <> ?
              AND ABS(amount - ?) < 0.01
              AND LOWER(payment_status) IN ('paid', 'completed', 'successful')
              AND ABS((julianday(payment_date) - julianday(?)) * 1440) <= ?
            ORDER BY payment_date, payment_id
            """,
            (
                customer_id,
                payment_id,
                selected["amount"],
                selected["payment_date"],
                window_minutes,
            ),
        ).fetchall()
    return [dict(row) for row in rows]


def create_refund_request(
    db_path: str | Path, customer_id: str, payment_id: str, reason: str
) -> dict | None:
    """Create a pending review record only; this function never issues a refund."""
    customer_id = _normalize_customer_id(customer_id)
    payment_id = _normalize_payment_id(payment_id)
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("reason must contain 1 to 500 characters")

    with closing(get_connection(db_path)) as connection:
        payment = connection.execute(
            "SELECT payment_id FROM payments WHERE customer_id = ? AND payment_id = ?",
            (customer_id, payment_id),
        ).fetchone()
        if payment is None:
            return None

        cursor = connection.execute(
            """
            INSERT INTO refund_requests
                (customer_id, payment_id, reason, request_status)
            VALUES (?, ?, ?, 'pending_review')
            """,
            (customer_id, payment_id, reason.strip()),
        )
        request_id = cursor.lastrowid
        connection.commit()

        row = connection.execute(
            """
            SELECT request_id, customer_id, payment_id, reason, request_status, created_at
            FROM refund_requests
            WHERE request_id = ? AND customer_id = ?
            """,
            (request_id, customer_id),
        ).fetchone()
    return dict(row) if row else None


def get_refund_request(
    db_path: str | Path, customer_id: str, request_id: int
) -> dict | None:
    """Retrieve a refund-review request only for its owning customer."""
    customer_id = _normalize_customer_id(customer_id)
    if not isinstance(request_id, int) or request_id < 1:
        raise ValueError("request_id must be a positive integer")

    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            """
            SELECT request_id, customer_id, payment_id, reason, request_status, created_at
            FROM refund_requests
            WHERE customer_id = ? AND request_id = ?
            """,
            (customer_id, request_id),
        ).fetchone()
    return dict(row) if row else None
