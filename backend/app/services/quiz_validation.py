"""
Validation of AI-generated multiple-choice questions (S7 / W12).

A question is kept only when it has:
- a real question text (and it is not a duplicate of an earlier one),
- exactly four non-empty, distinct options,
- exactly one correct answer, given as a letter A-D (or Bangla ক-ঘ) that
  points at one of the options, and
- an explanation that does not name a different answer than the key.

Everything else is rejected with a reason so the caller can log it, retry, or
tell the user, instead of showing a student a question with a wrong answer key.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

LETTERS = "ABCD"
_BANGLA = {"ক": "A", "খ": "B", "গ": "C", "ঘ": "D"}

_NOISE = re.compile(r"^(?:(?:the|correct|right|answer|option|choice|ans|is)\b[\s:.\-]*)+", re.IGNORECASE)
_FIRST = re.compile(r"^[\s\(\[\*\"']*([A-Da-dকখগঘ])(?![A-Za-z])")
_MULTI = re.compile(r"\b[A-D]\b\s*(?:,|&|/|\band\b|\bor\b)\s*\(?\b[A-D]\b", re.IGNORECASE)
_EXPLAINED = re.compile(
    r"(?:correct\s+answer|right\s+answer|answer|option|choice)\s*(?:is|:|=)?\s*[\(\[]?([A-D])\b"
)
_OPTION_PREFIX = re.compile(r"^[\(\[]?[A-Da-dকখগঘ][\)\]\.]\s*")


def parse_answer_letter(raw: Optional[str]) -> Optional[str]:
    """
    'B', 'b)', 'Option B', 'The answer is B', 'B) Paris', 'খ' -> 'B'.
    None when there is no letter or more than one ('A and C', 'A, B').
    """
    if not raw:
        return None
    text = raw.strip()
    if _MULTI.search(text):
        return None
    text = _NOISE.sub("", text).strip()
    match = _FIRST.match(text)
    if not match:
        return None
    letter = match.group(1)
    if letter in _BANGLA:
        return _BANGLA[letter]
    if letter.islower() and not re.match(r"[a-d](?:[\)\.:]|$)", text):
        return None  # a lowercase 'a' that starts a word/article, not a choice
    return letter.upper()


def _clean_option(option: Any) -> str:
    return _OPTION_PREFIX.sub("", str(option or "").strip()).strip()


def validate_question(q: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """Return (clean question or None, reasons it was rejected)."""
    reasons: List[str] = []

    question = " ".join(str(q.get("question") or "").split())
    if len(question) < 8:
        reasons.append("question text missing or too short")

    options = [_clean_option(o) for o in (q.get("options") or [])]
    if len(options) != 4:
        reasons.append(f"needs exactly 4 options, got {len(options)}")
    if any(not o for o in options):
        reasons.append("empty option")
    non_empty = [o.lower() for o in options if o]
    if len(set(non_empty)) != len(non_empty):
        reasons.append("duplicate options")

    raw_answer = q.get("correct_raw", q.get("correct"))
    letter = parse_answer_letter(raw_answer if isinstance(raw_answer, str) else None)
    if letter is None:
        reasons.append("no single correct answer")
    elif len(options) == 4 and LETTERS.index(letter) >= len(options):
        reasons.append("correct answer points at a missing option")

    explanation = str(q.get("explanation") or "").strip()
    if letter and explanation:
        named = {m.upper() for m in _EXPLAINED.findall(explanation)}
        if named and named != {letter}:
            reasons.append(f"explanation names {sorted(named)} but the key is {letter}")

    if reasons:
        return None, reasons
    clean = {k: v for k, v in q.items() if k not in ("correct_raw", "question_lines")}
    clean.update(question=question, options=options, correct=letter, explanation=explanation)
    return clean, []


def validate_questions(
    questions: List[Dict[str, Any]]
) -> Tuple[List[Dict[str, Any]], List[Tuple[int, List[str]]]]:
    """Validate a list; returns (valid questions, [(position, reasons)] for rejected ones)."""
    valid: List[Dict[str, Any]] = []
    rejected: List[Tuple[int, List[str]]] = []
    seen = set()
    for position, q in enumerate(questions):
        clean, reasons = validate_question(q)
        if clean is not None:
            key = clean["question"].lower()
            if key in seen:
                clean, reasons = None, ["duplicate question"]
            else:
                seen.add(key)
        if clean is None:
            rejected.append((position, reasons))
        else:
            valid.append(clean)
    return valid, rejected
