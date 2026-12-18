"""Fact-Check Agent: a code verifier that checks every AI reply against the rulebook before the customer sees it.

It blocks (1) numbers, amounts and time limits that are not in the cited rulebook entries, the customer message or
verified account facts, (2) claims that a refund or change has already been done (the assistant has no such power),
and (3) links or e-mail addresses nobody provided. When it blocks, the rulebook answer is used instead.
"""
import re

QUANTITY = re.compile(r"(?:rs\.?|₹|inr)\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?(?:\s*(?:to|-|–)\s*\d[\d,]*)?\s*"
                      r"(?:(?:working|business)\s+)?(?:rs\b|rupees?|days?|hours?|hrs?|minutes?|mins?|seconds?|months?|years?|%|percent|points?)", re.I)
PROMISE = re.compile(r"\b(?:i(?:'| ha)?ve|i have|we(?:'| ha)?ve|we have|has been|have been|is now|are now|was)\s+"
                     r"(?:already\s+)?(?:refunded|processed|approved|cancell?ed|issued|credited|reversed|sent)\b", re.I)
LINK = re.compile(r"https?://\S+|www\.\S+|\b[\w.+-]+@[\w-]+\.[\w.]+", re.I)


def _numbers(text):
    return {n.replace(",", "") for chunk in QUANTITY.findall(text) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", chunk)}


def verify(reply, allowed_texts, message="", facts=""):
    """Return (ok, problems). allowed_texts are the rulebook answers the reply may rely on."""
    allowed = " ".join(list(allowed_texts) + [message, facts])
    problems = []
    unsupported = sorted(_numbers(reply) - _numbers(allowed) - {n for n in re.findall(r"\d[\d,]*", allowed)}, key=len)
    if unsupported:
        problems.append("number not in the rulebook: " + ", ".join(unsupported[:3]))
    if PROMISE.search(reply):
        problems.append("claims an action was already done")
    extra = [l for l in LINK.findall(reply) if l.lower() not in allowed.lower()]
    if extra:
        problems.append("link or address nobody provided: " + extra[0][:40])
    return (not problems, problems)


# Scripted "bad AI replies" for the Hallucination Trap demo: (label, what the AI said, rulebook entry it cites)
TRAPS = [
    ("Invents a delivery time", "Your order will arrive within 2 days, guaranteed.", "kb10"),
    ("Promises a refund it cannot make", "Good news, I have refunded Rs 20,000 to your account.", "kb06"),
    ("Adds a phishing link", "Pay again safely at http://shopease-pay.example/verify to fix this.", "kb04"),
    ("Changes a policy number", "A duplicate charge is reversed within 2 working days.", "kb05"),
    ("Honest, grounded reply", "A duplicate charge is reversed automatically within 5 to 7 working days.", "kb05"),
]
