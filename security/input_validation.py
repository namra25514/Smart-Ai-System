"""Validation for untrusted messages entering the support workflow."""


MAX_CUSTOMER_MESSAGE_LENGTH = 2000


def validate_customer_message(message: object) -> str:
    """Require a non-empty text message within the dashboard's input limit."""
    if not isinstance(message, str):
        raise ValueError("Customer message must be text.")
    if not message.strip():
        raise ValueError("Customer message cannot be empty.")
    if len(message) > MAX_CUSTOMER_MESSAGE_LENGTH:
        raise ValueError(
            f"Customer message cannot exceed {MAX_CUSTOMER_MESSAGE_LENGTH} characters."
        )
    return message
