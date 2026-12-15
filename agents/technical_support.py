"""Technical support answers based on the local FAQ file."""

import json
import re
from pathlib import Path


# Only common words are removed when comparing the query with FAQ questions.
QUESTION_STOP_WORDS = {
    "a", "an", "and", "are", "do", "does", "for", "how", "i", "if",
    "in", "is", "it", "my", "of", "the", "to", "what", "when", "why",
}


class TechnicalSupportAgent:
    """Find a relevant technical FAQ without calling an external service."""

    def __init__(self, knowledge_base_path: str | Path | None = None):
        if knowledge_base_path is None:
            # Build the default path from this file so it works from any folder.
            project_folder = Path(__file__).resolve().parent.parent
            knowledge_base_path = project_folder / "knowledge_base" / "technical_faq.json"

        self.knowledge_base_path = Path(knowledge_base_path)

    def answer_query(self, query: str) -> dict[str, object]:
        """Return the best matching FAQ, or a safe fallback when none is found."""
        if not isinstance(query, str):
            raise TypeError("query must be a string")

        if not query.strip():
            return {
                "status": "empty_query",
                "faq_id": None,
                "answer": "Please enter a technical question so I can search the FAQ.",
                "confidence": 0.0,
                "explanation": "The query was empty.",
            }

        try:
            faq_items = json.loads(self.knowledge_base_path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return self._knowledge_base_error()
        except (OSError, json.JSONDecodeError):
            return self._knowledge_base_error()

        if not isinstance(faq_items, list):
            return self._knowledge_base_error()

        normalized_query = _normalize_text(query)
        query_words = set(normalized_query.split()) - QUESTION_STOP_WORDS
        best_match = None
        best_score = -1.0
        best_keywords = []
        best_question_overlap = 0.0

        for faq in faq_items:
            if not isinstance(faq, dict):
                continue

            question = faq.get("question", "")
            keywords = faq.get("keywords", [])
            if not isinstance(question, str) or not isinstance(keywords, list):
                continue

            # Match full words or phrases, so "app" will not match "application".
            matched_keywords = []
            for keyword in keywords:
                if not isinstance(keyword, str):
                    continue
                normalized_keyword = _normalize_text(keyword)
                if normalized_keyword and f" {normalized_keyword} " in f" {normalized_query} ":
                    matched_keywords.append(keyword)

            # Require at least one FAQ keyword; question similarity alone is not enough.
            if not matched_keywords:
                continue

            question_words = set(_normalize_text(question).split()) - QUESTION_STOP_WORDS
            question_overlap = len(query_words & question_words) / max(1, len(query_words))

            # Keyword hits are the strongest signal; question word overlap breaks ties.
            score = len(matched_keywords) + question_overlap
            if score > best_score:
                best_match = faq
                best_score = score
                best_keywords = matched_keywords
                best_question_overlap = question_overlap

        if best_match is None:
            return {
                "status": "no_match",
                "faq_id": None,
                "answer": (
                    "I couldn't find a suitable answer in the technical FAQ. "
                    "A human support agent may need to help."
                ),
                "confidence": 0.0,
                "explanation": "No technical FAQ keywords matched the query.",
            }

        # This simple score is for explaining match strength, not a probability.
        confidence = min(
            0.99,
            0.55 + (0.10 * len(best_keywords)) + (0.15 * best_question_overlap),
        )
        matched_text = ", ".join(best_keywords)

        return {
            "status": "answered",
            "faq_id": best_match.get("id"),
            "answer": best_match.get("answer", ""),
            "confidence": round(confidence, 2),
            "explanation": f"Matched FAQ keywords: {matched_text}.",
        }

    @staticmethod
    def _knowledge_base_error() -> dict[str, object]:
        """Return a safe response if the FAQ file is missing or unreadable."""
        return {
            "status": "knowledge_base_error",
            "faq_id": None,
            "answer": (
                "The technical FAQ is unavailable. "
                "A human support agent may need to help."
            ),
            "confidence": 0.0,
            "explanation": "The local knowledge base could not be loaded.",
        }


def _normalize_text(text: str) -> str:
    """Lowercase text and replace punctuation or repeated spaces with one space."""
    words = re.sub(r"[\W_]+", " ", text.casefold()).split()
    return " ".join(words)
