"""
Teacher Quiz Schemas (MIM — FR-QZ-01..09, FR-ANL-03/04)

A teacher writes MCQ questions for one of their courses, tags each question with a topic and
a difficulty, then publishes the quiz for a start/end time window. Students enrolled in the
course take it under a countdown timer.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.security import reject_mongo_operators

MIN_OPTIONS = 2
MAX_OPTIONS = 6
MAX_QUESTIONS = 100


class Difficulty(str, Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


def _to_utc(value: datetime) -> datetime:
    """Treat naive datetimes as UTC and convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _clean(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    reject_mongo_operators({"value": value})
    return value.strip()


# ---------------------------------------------------------------- questions (FR-QZ-01/02)

class QuizQuestionIn(BaseModel):
    """One MCQ: 2–6 distinct options, exactly one correct (FR-QZ-01), topic + difficulty (FR-QZ-02)."""

    text: str = Field(..., min_length=1, max_length=2000)
    options: List[str] = Field(..., min_length=MIN_OPTIONS, max_length=MAX_OPTIONS)
    correct_index: int = Field(..., ge=0, description="Index of the single correct option")
    topic: str = Field(..., min_length=1, max_length=80)
    difficulty: Difficulty = Difficulty.MEDIUM
    explanation: str = Field(default="", max_length=2000)

    @field_validator("text", "topic", "explanation")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _clean(value)

    @field_validator("options")
    @classmethod
    def clean_options(cls, options: List[str]) -> List[str]:
        cleaned = [_clean(option) for option in options]
        if any(not option for option in cleaned):
            raise ValueError("Options cannot be blank")
        if any(len(option) > 500 for option in cleaned):
            raise ValueError("Each option must be at most 500 characters")
        if len({option.lower() for option in cleaned}) != len(cleaned):
            raise ValueError("Options must be different from each other")
        return cleaned

    @model_validator(mode="after")
    def check_question(self):
        if not self.text:
            raise ValueError("Question text cannot be blank")
        if not self.topic:
            raise ValueError("Topic cannot be blank")
        if self.correct_index >= len(self.options):
            raise ValueError("correct_index must point to one of the options")
        return self


class QuizQuestionOut(BaseModel):
    """A question as the teacher sees it (with the answer)."""

    id: str
    text: str
    options: List[str]
    correct_index: int
    topic: str
    difficulty: Difficulty
    explanation: str = ""


# ---------------------------------------------------------------- quiz (FR-QZ-01/03/05/07)

class QuizCreateRequest(BaseModel):
    course_id: str = Field(..., min_length=1, max_length=100)
    title: str = Field(..., min_length=1, max_length=150)
    description: str = Field(default="", max_length=2000)
    duration_minutes: int = Field(default=30, ge=1, le=300, description="Countdown length (FR-QZ-04)")
    max_attempts: int = Field(default=1, ge=1, le=20, description="FR-QZ-07, default 1")
    shuffle_questions: bool = Field(default=True, description="FR-QZ-05")
    shuffle_options: bool = Field(default=True, description="FR-QZ-05")
    questions: List[QuizQuestionIn] = Field(default_factory=list, max_length=MAX_QUESTIONS)

    @field_validator("course_id", "title", "description")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return _clean(value)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        if not value:
            raise ValueError("Title cannot be blank")
        return value


class QuizUpdateRequest(BaseModel):
    """Every field is optional; `questions` replaces the whole list."""

    title: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = Field(default=None, max_length=2000)
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=300)
    max_attempts: Optional[int] = Field(default=None, ge=1, le=20)
    shuffle_questions: Optional[bool] = None
    shuffle_options: Optional[bool] = None
    questions: Optional[List[QuizQuestionIn]] = Field(default=None, max_length=MAX_QUESTIONS)

    @field_validator("title", "description")
    @classmethod
    def clean_text(cls, value: Optional[str]) -> Optional[str]:
        value = _clean(value)
        return value

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value:
            raise ValueError("Title cannot be blank")
        return value


class QuizPublishRequest(BaseModel):
    """FR-QZ-03: the quiz can be taken only between start_at and end_at (UTC)."""

    start_at: datetime = Field(..., description="ISO 8601; naive values are treated as UTC")
    end_at: datetime = Field(..., description="ISO 8601; naive values are treated as UTC")

    @field_validator("start_at", "end_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return _to_utc(value)

    @model_validator(mode="after")
    def check_window(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        if self.end_at <= datetime.now(timezone.utc):
            raise ValueError("end_at must be in the future")
        return self


class QuizResponse(BaseModel):
    """A quiz. `questions` is filled only for the teacher who owns it (or an admin)."""

    id: str
    course_id: str
    course_title: str = ""
    teacher_id: str
    title: str
    description: str = ""
    duration_minutes: int
    max_attempts: int
    shuffle_questions: bool
    shuffle_options: bool
    status: str = Field(..., description="draft | published")
    window_status: str = Field(..., description="draft | upcoming | open | closed")
    start_at: Optional[str] = None
    end_at: Optional[str] = None
    question_count: int
    topics: List[str] = Field(default_factory=list)
    questions: Optional[List[QuizQuestionOut]] = None
    created_at: str
    updated_at: Optional[str] = None
    # Teacher view
    attempt_count: Optional[int] = None
    student_count: Optional[int] = None
    average_percent: Optional[float] = None
    # Student view
    attempts_used: Optional[int] = None
    attempts_left: Optional[int] = None
    in_progress_attempt_id: Optional[str] = None
    best_percent: Optional[float] = None


class QuizListResponse(BaseModel):
    total: int
    quizzes: List[QuizResponse]


# ---------------------------------------------------------------- attempts (FR-QZ-04/05/09)

class AttemptQuestion(BaseModel):
    """A question as a student sees it while taking the quiz: no answer, options in shown order."""

    id: str
    text: str
    options: List[str]
    topic: str
    difficulty: Difficulty


class AttemptAnswersRequest(BaseModel):
    """question_id -> index of the chosen option, in the order the options were shown."""

    answers: Dict[str, int] = Field(default_factory=dict)

    @field_validator("answers")
    @classmethod
    def check_answers(cls, answers: Dict[str, int]) -> Dict[str, int]:
        if len(answers) > MAX_QUESTIONS:
            raise ValueError("Too many answers")
        for question_id, choice in answers.items():
            reject_mongo_operators({"value": question_id})
            if choice < 0 or choice >= MAX_OPTIONS:
                raise ValueError("Answer index out of range")
        return answers


class TopicScore(BaseModel):
    """Correct/total for one topic (FR-QZ-09, FR-ANL-03)."""

    topic: str
    correct: int
    total: int
    accuracy: float = Field(..., description="Percent correct, 0–100")


class QuestionResult(BaseModel):
    id: str
    text: str
    options: List[str]
    topic: str
    difficulty: Difficulty
    your_index: Optional[int] = None
    correct_index: int
    is_correct: bool
    explanation: str = ""


class AttemptResponse(BaseModel):
    id: str
    quiz_id: str
    quiz_title: str = ""
    student_id: str
    student_name: str = ""
    status: str = Field(..., description="in_progress | submitted")
    started_at: str
    expires_at: str = Field(..., description="Auto-submit time (FR-QZ-04)")
    server_time: str = Field(..., description="Lets the client correct its clock for the countdown")
    submitted_at: Optional[str] = None
    auto_submitted: bool = False
    questions: Optional[List[AttemptQuestion]] = None
    saved_answers: Dict[str, int] = Field(default_factory=dict)
    # Filled once submitted
    correct: Optional[int] = None
    total: Optional[int] = None
    percent: Optional[float] = None
    topic_scores: Optional[List[TopicScore]] = None
    results: Optional[List[QuestionResult]] = None


class AttemptListResponse(BaseModel):
    total: int
    attempts: List[AttemptResponse]


# ---------------------------------------------------------------- analytics (FR-ANL-03/04)

class TopicAnalyticsResponse(BaseModel):
    """Topic-wise accuracy over all of a student's answers, and their weak areas."""

    topics: List[TopicScore]
    weak_areas: List[TopicScore] = Field(
        ..., description="Topics with accuracy < 60% and at least 5 answers (FR-ANL-04)"
    )
    total_answers: int
    weak_threshold_percent: float
    weak_min_answers: int
