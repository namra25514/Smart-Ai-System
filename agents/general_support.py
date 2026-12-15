"""General support answers based only on the local fictional FAQ."""

import json
import re
from pathlib import Path


# These common words do not help distinguish one FAQ question from another.
QUESTION_STOP_WORDS = {
    "a", "an", "and", "are", "can", "do", "does", "for", "how", "i",
    "in", "is", "it", "me", "my", "of", "the", "to", "what", "which",
}


class GeneralSupportAgent:
    """Find an answer in the local FAQ without inventing company policies."""

    def __init__(self, knowledge_base_path: str | Path | None = None):
        if knowledge_base_path is None:
            # Resolve from this module so the FAQ can be found from any working folder.
            project_folder = Path(__file__).resolve().parent.parent
            knowledge_base_path = project_folder / "knowledge_base" / "general_faq.json"

        self.knowledge_base_path = Path(knowledge_base_path)

    def answer_query(self, query: str) -> dict[str, object]:
        """Return the most relevant FAQ answer or a safe fallback."""
        if not isinstance(query, str):
            raise TypeError("query must be a string")

        if not query.strip():
            return {
                "status": "empty_query",
                "faq_id": None,
                "answer": "Please enter a question so I can search the general support FAQ.",
                "confidence": 0.0,
                "explanation": "The query was empty.",
            }

        try:
            faq_items = json.loads(self.knowledge_base_path.read_text(encoding="utf-8-sig"))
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
        best_question_terms = []

        for faq in faq_items:
            if not isinstance(faq, dict):
                continue

            question = faq.get("question", "")
            keywords = faq.get("keywords", [])
            if not isinstance(question, str) or not isinstance(keywords, list):
                continue

            # Compare normalized whole words and phrases, not partial substrings.
            matched_keywords = []
            for keyword in keywords:
                if not isinstance(keyword, str):
                    continue
                normalized_keyword = _normalize_text(keyword)
                if normalized_keyword and f" {normalized_keyword} " in f" {normalized_query} ":
                    matched_keywords.append(keyword)

            question_words = set(_normalize_text(question).split()) - QUESTION_STOP_WORDS
            matched_question_terms = sorted(query_words & question_words)
            question_overlap = len(matched_question_terms) / max(1, len(query_words))

            # Accept a direct keyword match, or strong wording overlap with the FAQ question.
            if not matched_keywords and question_overlap < 0.5:
                continue

            # Keyword matches lead; shared question terms help choose among close matches.
            score = len(matched_keywords) + question_overlap
            if score > best_score:
                best_match = faq
                best_score = score
                best_keywords = matched_keywords
                best_question_overlap = question_overlap
                best_question_terms = matched_question_terms

        if best_match is None:
            return {
                "status": "no_match",
                "faq_id": None,
                "answer": (
                    "I couldn't find that information in the general support FAQ. "
                    "A human support agent may need to help."
                ),
                "confidence": 0.0,
                "explanation": "No suitable FAQ keywords or question wording matched.",
            }

        # This score explains relative match strength; it is not a probability.
        confidence = min(
            0.99,
            0.55 + (0.10 * len(best_keywords)) + (0.15 * best_question_overlap),
        )
        if best_keywords:
            explanation = "Matched FAQ keywords: " + ", ".join(best_keywords) + "."
        else:
            explanation = "Matched FAQ question wording: " + ", ".join(best_question_terms) + "."

        return {
            "status": "answered",
            "faq_id": best_match.get("id"),
            "answer": best_match.get("answer", ""),
            "confidence": round(confidence, 2),
            "explanation": explanation,
        }

    @staticmethod
    def _knowledge_base_error() -> dict[str, object]:
        """Return a clear fallback if the FAQ file is missing or unreadable."""
        return {
            "status": "knowledge_base_error",
            "faq_id": None,
            "answer": (
                "The general support FAQ is unavailable. "
                "A human support agent may need to help."
            ),
            "confidence": 0.0,
            "explanation": "The local general FAQ could not be loaded.",
        }


def _normalize_text(text: str) -> str:
    """Lowercase text and replace punctuation or repeated spaces with one space."""
    words = re.sub(r"[\W_]+", " ", text.casefold()).split()
    return " ".join(words)
