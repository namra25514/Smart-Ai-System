"""Keyword-based classification for customer support messages."""

import re


# The classifier can return more than one intent for a single message.
INTENT_KEYWORDS = {
    "technical": (
        "application",
        "app",
        "software",
        "crash",
        "crashes",
        "crashing",
        "error",
        "bug",
        "broken",
        "not working",
        "doesn't work",
        "does not work",
        "won't open",
        "login",
        "log in",
        "sign in",
        "cannot access",
        "can't access",
        "wifi",
        "wi fi",
        "wireless",
        "internet",
        "websites will not load",
        "websites not opening",
        "slow computer",
        "slow laptop",
        "computer running slowly",
        "computer is running slowly",
        "computer is running very slowly",
        "running very slowly",
        "computer performance",
        "improve its performance",
    ),
    "billing": (
        "billing",
        "bill",
        "charged",
        "charge",
        "payment",
        "paid",
        "invoice",
        "refund",
        "duplicate payment",
        "cancel subscription",
    ),
    "general": (
        "company",
        "plan",
        "price",
        "pricing",
        "feature",
        "service",
        "policy",
        "membership",
        "general question",
        "customer support platform",
        "support platform",
        "platform capabilities",
        "what services",
    ),
}

ESCALATION_PHRASES = (
    "talk to a human",
    "speak to a human",
    "speak to human support",
    "connect me to a human",
    "talk to an agent",
    "connect me to an agent",
    "speak to an agent",
    "speak with an agent",
    "talk to a manager",
    "speak to a manager",
    "connect me to a manager",
    "not satisfied with the support",
    "not satisfied with support",
    "not happy with the support",
    "not happy with support",
    "real person",
    "supervisor",
    "representative",
)


def _normalize_text(text: str) -> str:
    """Lowercase text and turn punctuation or repeated spaces into one space."""
    words = re.sub(r"[\W_]+", " ", text.casefold()).split()
    return " ".join(words)


def _find_first_keyword(message: str, keywords: tuple[str, ...]) -> int | None:
    """Return the position of the first matching whole word or phrase."""
    # Normalize both sides so punctuation, capitalization, and extra spaces
    # do not prevent a phrase from matching.
    normalized_message = " " + _normalize_text(message) + " "
    first_position = None

    for keyword in keywords:
        normalized_keyword = _normalize_text(keyword)
        position = normalized_message.find(" " + normalized_keyword + " ")

        if position >= 0 and (first_position is None or position < first_position):
            first_position = position

    return first_position


def classify_message(message: str) -> dict[str, object]:
    """Classify a customer message and return a beginner-friendly result.

    Intents are ordered by where their matching keywords first appear in the
    message. If nothing matches, ``general`` is used as the fallback intent.
    """
    if not isinstance(message, str):
        raise TypeError("message must be a string")

    matched_intents = []
    for intent, keywords in INTENT_KEYWORDS.items():
        position = _find_first_keyword(message, keywords)
        if position is not None:
            matched_intents.append((position, intent))

    # Keep results in the same order that their topics appear in the message.
    matched_intents.sort(key=lambda item: item[0])
    intents = [intent for _, intent in matched_intents]

    if not intents:
        intents = ["general"]
        explanation = "No supported keywords were found, so general was used as the fallback intent."
    else:
        explanation = "Detected keywords for: " + ", ".join(intents) + "."

    # These phrases indicate the customer wants a person to follow up.
    escalation_required = _find_first_keyword(message, ESCALATION_PHRASES) is not None
    if escalation_required:
        explanation += " The message also requests human support or expresses dissatisfaction."

    return {
        "original_message": message,
        "intents": intents,
        "escalation_required": escalation_required,
        "explanation": explanation,
    }
