"""S7: AI-generated quiz questions must have one correct answer and a consistent key."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from main import app
from app.api.deps import get_ai_service, get_current_user, get_document_service
from app.services.ai_service import AIService, QuizGenerationError
from app.services.quiz_validation import parse_answer_letter, validate_question, validate_questions


def q(**over):
    base = {
        "question": "Which data structure uses LIFO order?",
        "options": ["Queue", "Stack", "Tree", "Graph"],
        "correct_raw": "B",
        "explanation": "A stack removes the most recently added item first.",
    }
    base.update(over)
    return base


# ---- answer letters ---------------------------------------------------------

@pytest.mark.parametrize("raw,expected", [
    ("B", "B"), ("b)", "B"), ("Option B", "B"), ("The answer is B", "B"),
    ("B) Stack", "B"), ("খ", "B"), ("ঘ", "D"), ("Correct Answer: C) x", "C"),
    ("A and C", None), ("A, B", None), ("a stack", None), ("", None), (None, None),
    ("E", None),
])
def test_parse_answer_letter(raw, expected):
    assert parse_answer_letter(raw) == expected


# ---- single question --------------------------------------------------------

def test_good_question_is_cleaned_and_keyed():
    clean, reasons = validate_question(q(options=["A) Queue", "B) Stack", "C) Tree", "D) Graph"]))
    assert reasons == [] and clean["correct"] == "B"
    assert clean["options"] == ["Queue", "Stack", "Tree", "Graph"]
    assert "correct_raw" not in clean


@pytest.mark.parametrize("bad,reason", [
    (dict(options=["Queue", "Stack", "Tree"]), "exactly 4 options"),
    (dict(options=["Queue", "Stack", "Tree", "Graph", "Heap"]), "exactly 4 options"),
    (dict(options=["Queue", "Stack", "stack", "Graph"]), "duplicate options"),
    (dict(options=["Queue", "", "Tree", "Graph"]), "empty option"),
    (dict(correct_raw="A and B"), "no single correct answer"),
    (dict(correct_raw=None), "no single correct answer"),
    (dict(correct_raw="Z"), "no single correct answer"),
    (dict(question="Hi?"), "too short"),
    (dict(explanation="The correct answer is C because it is last-in first-out."), "explanation names"),
])
def test_bad_questions_are_rejected_with_reason(bad, reason):
    clean, reasons = validate_question(q(**bad))
    assert clean is None
    assert any(reason in r for r in reasons), reasons


def test_explanation_agreeing_with_key_is_fine():
    clean, _ = validate_question(q(explanation="The correct answer is B because a stack is LIFO."))
    assert clean is not None


def test_duplicate_questions_are_dropped():
    valid, rejected = validate_questions([q(), q(), q(question="Which structure is FIFO order?",
                                                      options=["Queue", "Stack", "Tree", "Graph"],
                                                      correct_raw="A")])
    assert len(valid) == 2 and rejected == [(1, ["duplicate question"])]


# ---- parser regressions -----------------------------------------------------

@pytest.fixture
def ai():
    svc = AIService.__new__(AIService)
    svc.active_provider = "groq"
    return svc


def test_explanation_mentioning_answer_does_not_change_the_key(ai):
    raw = """Question 1: Which data structure uses LIFO order?
A) Queue
B) Stack
C) Tree
D) Graph
Correct: B
Explanation: The answer is B because a stack removes the newest item first."""
    [parsed] = ai._parse_exam_questions(raw)
    assert parsed["correct"] == "B"
    assert parsed["explanation"].startswith("The answer is B")


def test_word_question_inside_explanation_does_not_start_a_new_question(ai):
    raw = """Question 1: Which data structure uses LIFO order?
A) Queue
B) Stack
C) Tree
D) Graph
Correct: B
Explanation: Note: this question tests basic ordering rules.
Question 2: Which structure is FIFO order?
A) Queue
B) Stack
C) Tree
D) Graph
Correct: A
Explanation: Queues serve the oldest item first."""
    parsed = ai._parse_exam_questions(raw)
    assert [p["correct"] for p in parsed] == ["B", "A"]


def test_bangla_answer_key_and_multiline_question(ai):
    raw = """প্রশ্ন 1: বাংলাদেশের রাজধানী
কোন শহর?
ক) চট্টগ্রাম
খ) ঢাকা
গ) সিলেট
ঘ) খুলনা
সঠিক উত্তর: খ
ব্যাখ্যা: ঢাকা বাংলাদেশের রাজধানী।"""
    [parsed] = ai._parse_exam_questions(raw)
    assert parsed["correct"] == "B" and parsed["options"][1] == "ঢাকা"
    assert "কোন শহর" in parsed["question"]


def test_invalid_questions_are_filtered_out_of_a_batch(ai):
    raw = """Question 1: Which data structure uses LIFO order?
A) Queue
B) Stack
C) Tree
D) Graph
Correct: B
Explanation: LIFO.
Question 2: Which structure is FIFO order here?
A) Queue
B) Queue
C) Tree
D) Graph
Correct: A
Explanation: FIFO."""
    parsed = ai._parse_exam_questions(raw)
    assert len(parsed) == 1 and parsed[0]["question"].startswith("Which data structure")


def test_garbage_gives_no_questions(ai):
    assert ai._parse_exam_questions("Sorry, I cannot help with that.") == []


# ---- retry / fallback behaviour ---------------------------------------------

GOOD = """Question 1: Which data structure uses LIFO order?
A) Queue
B) Stack
C) Tree
D) Graph
Correct: B
Explanation: LIFO."""


def test_retries_once_then_succeeds(ai):
    ai.generate_response = MagicMock(side_effect=["unusable output", GOOD])
    questions = ai._valid_questions("prompt", 5, "stacks")
    assert len(questions) == 1 and ai.generate_response.call_count == 2


def test_live_ai_that_keeps_failing_raises_instead_of_demo_questions(ai):
    ai.generate_response = MagicMock(return_value="unusable output")
    with pytest.raises(QuizGenerationError):
        ai._valid_questions("prompt", 3, "stacks")
    assert ai.generate_response.call_count == 2


def test_demo_mode_still_returns_demo_exam(ai):
    ai.active_provider = None
    ai.generate_response = MagicMock(return_value="Demo Mode Response")
    questions = ai._valid_questions("prompt", 3, "stacks")
    assert questions and questions[0]["question"].startswith("Sample question")
    assert ai.generate_response.call_count == 1  # no pointless retry in demo mode


def test_result_is_capped_to_requested_count(ai):
    ai.generate_response = MagicMock(return_value=GOOD + "\n" + GOOD.replace("LIFO order", "LIFO behaviour"))
    assert len(ai._valid_questions("prompt", 1, "stacks")) == 1


@pytest.mark.asyncio
async def test_document_quiz_prompt_includes_format_rules(ai):
    ai.generate_response = MagicMock(return_value=GOOD)
    questions = await ai.generate_quiz_from_text("Stacks are LIFO structures.", num_questions=2)
    prompt = ai.generate_response.call_args.args[0]
    assert "exactly ONE correct answer" in prompt and "Stacks are LIFO" in prompt
    assert questions[0]["correct"] == "B"


# ---- API --------------------------------------------------------------------

def test_quiz_endpoint_returns_502_when_ai_cannot_make_a_valid_quiz(test_client):
    doc_service = SimpleNamespace(
        get_document=AsyncMock(return_value=SimpleNamespace(processing_status="completed")),
        get_document_text_chunks=AsyncMock(return_value=["lecture text"]),
    )
    failing_ai = SimpleNamespace(
        generate_quiz_from_text=AsyncMock(side_effect=QuizGenerationError("could not make a quiz")))
    app.dependency_overrides[get_document_service] = lambda: doc_service
    app.dependency_overrides[get_ai_service] = lambda: failing_ai
    app.dependency_overrides[get_current_user] = lambda: {"id": "quiz-user"}
    try:
        res = test_client.post("/api/documents/d1/process", json={"action": "generate_quiz"})
    finally:
        for dep in (get_document_service, get_ai_service, get_current_user):
            app.dependency_overrides.pop(dep, None)
    assert res.status_code == 502
    assert "could not make a quiz" in res.json()["detail"]
