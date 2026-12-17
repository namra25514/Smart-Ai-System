"""Small, testable helpers for dashboard session analytics."""


def summarize_requests(request_records: list[dict]) -> dict[str, int]:
    """Count queries and workflow outcomes from recorded workflow results."""
    summary = {
        "total_queries": len(request_records),
        "billing_queries": 0,
        "technical_queries": 0,
        "general_queries": 0,
        "escalations": 0,
    }

    for record in request_records:
        intents = record.get("intents", [])
        if not isinstance(intents, list):
            intents = []

        summary["billing_queries"] += int("billing" in intents)
        summary["technical_queries"] += int("technical" in intents)
        summary["general_queries"] += int("general" in intents)
        summary["escalations"] += int(record.get("escalation_required") is True)

    return summary
