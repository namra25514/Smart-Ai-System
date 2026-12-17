"""Combine specialist findings into one polite customer-facing response."""

from collections.abc import Mapping, Sequence
import re
from typing import Any
import json
import os
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


UNRESOLVED_STATUSES = {
    "empty_query",
    "invalid_customer_id",
    "invalid_payment_id",
    "knowledge_base_error",
    "no_match",
    "customer_not_found",
    "error",
}

SPECIALIST_LABELS = {
    "technical": "Technical support",
    "technical_support": "Technical support",
    "billing": "Billing support",
    "general": "General support",
    "general_support": "General support",
}


class ResponseAgent:
    """Build a response only from facts supplied by specialist agents."""

    def compose_response(
        self,
        original_message: str,
        detected_intents: Sequence[str],
        specialist_results: Mapping[str, Any] | None,
        escalation_required: bool = False,
    ) -> str:
        """Combine specialist text and add a clear human-support notice if needed.

        The original message and intents are accepted for workflow consistency.
        The customer message is not repeated, and intents do not create facts.
        """
        if not isinstance(original_message, str):
            raise TypeError("original_message must be a string")
        if not isinstance(detected_intents, Sequence) or isinstance(detected_intents, str):
            raise TypeError("detected_intents must be a sequence of intent names")
        if specialist_results is not None and not isinstance(specialist_results, Mapping):
            raise TypeError("specialist_results must be a mapping or None")

        results = specialist_results or {}
        ordered_results = self._order_results(detected_intents, results)
        sections = []
        seen_sentences = set()
        unresolved_found = False

        for specialist_name, result in ordered_results:
            content, unresolved = self._extract_result_text(result)
            unresolved_found = unresolved_found or unresolved

            # Remove sentences already included by another specialist.
            content = self._remove_duplicate_sentences(content, seen_sentences)
            if content:
                label = SPECIALIST_LABELS.get(
                    specialist_name.casefold(), specialist_name.replace("_", " ").title()
                )
                sections.append(f"{label}: {content}")

        if not sections:
            sections.append(
                "I'm sorry, but no specialist findings were provided, so I can't give a reliable answer."
            )
            unresolved_found = True

        if escalation_required:
            sections.append("Your request requires human support.")
        elif unresolved_found and not any(
            "human support" in section.casefold() for section in sections
        ):
            sections.append("This issue may need help from a human support agent.")

        deterministic = "Hello,\n\n" + "\n\n".join(sections) + "\n\nThank you for contacting support."
        # Optional grounded language-model polish. The deterministic agent response
        # remains the fallback and is used whenever no key/network is available.
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            return deterministic
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        payload = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": (
                    "Rewrite the supplied support findings into a concise, polite customer reply. "
                    "Use ONLY facts present in the findings. Do not invent account, billing, refund, "
                    "ticket, policy, or resolution details. Preserve any human-support notice. "
                    "If findings are insufficient, say so clearly."
                )},
                {"role": "user", "content": deterministic},
            ],
        }
        request = Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=20) as response:
                result = json.loads(response.read().decode("utf-8"))
            polished = result["choices"][0]["message"]["content"].strip()
            return polished[:12000] if polished else deterministic
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, IndexError, OSError):
            return deterministic

    @staticmethod
    def _order_results(
        detected_intents: Sequence[str], specialist_results: Mapping[str, Any]
    ) -> list[tuple[str, Any]]:
        """Put results in intent order, then include any remaining results."""
        remaining = list(specialist_results.items())
        ordered = []

        for intent in detected_intents:
            normalized_intent = str(intent).casefold().replace("_agent", "")
            for item in remaining:
                if item[0].casefold().replace("_agent", "") == normalized_intent:
                    ordered.append(item)
                    remaining.remove(item)
                    break

        ordered.extend(remaining)
        return ordered

    @staticmethod
    def _extract_result_text(result: Any) -> tuple[str, bool]:
        """Read only text or fields explicitly supplied by a specialist."""
        if isinstance(result, str):
            return result.strip(), False

        if not isinstance(result, Mapping):
            return "", True

        status = str(result.get("status", "")).casefold()
        unresolved = status in UNRESOLVED_STATUSES

        # Prefer the specialist's customer-facing answer; use its explanation
        # when it did not provide a separate answer.
        answer = result.get("answer")
        explanation = result.get("explanation")
        if isinstance(answer, str) and answer.strip():
            content = answer.strip()
        elif isinstance(explanation, str) and explanation.strip():
            content = explanation.strip()
        else:
            content = ""
            unresolved = True

        # Preserve an explicit review state if the specialist returned it.
        request_status = result.get("request_status")
        if request_status == "pending_review" and "pending_review" not in content.casefold():
            content = (content + " Refund-review request status: pending_review.").strip()

        return content, unresolved

    @staticmethod
    def _remove_duplicate_sentences(text: str, seen_sentences: set[str]) -> str:
        """Keep each identical sentence only once across all specialist results."""
        kept_sentences = []
        for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
            sentence = sentence.strip()
            if not sentence:
                continue

            comparison_text = re.sub(r"\W+", " ", sentence.casefold()).strip()
            if comparison_text not in seen_sentences:
                seen_sentences.add(comparison_text)
                kept_sentences.append(sentence)

        return " ".join(kept_sentences)
