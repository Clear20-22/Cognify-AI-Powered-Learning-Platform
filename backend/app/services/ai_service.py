"""
AI Service - Handles AI/ML operations with Groq, Gemini, and Mock providers.
Refactored with Strategy, Factory Method, Chain of Responsibility, and Resilience Decorator patterns.
"""

import asyncio
import os
import re
import logging
from typing import List, Dict, Any, Optional
from app.core.config import get_settings
from app.core.security import SlidingWindowLimiter
from app.services.quiz_validation import validate_questions
from app.services.ai_providers import AIProviderFactory, AIProviderChain

logger = logging.getLogger(__name__)

# Shared per-user/per-IP AI request rate limiter (FR-AI-10)
ai_rate_limiter = SlidingWindowLimiter()


class AITimeoutError(Exception):
    """Raised when an AI provider call exceeds the configured timeout (FR-AI-09)."""


class QuizGenerationError(Exception):
    """Raised when the AI could not produce any valid quiz question (S7)."""


class AIRateLimitError(Exception):
    """Raised when a user exceeds the AI request rate limit (FR-AI-10)."""

    def __init__(self, retry_after: int, limit: int):
        self.retry_after = retry_after
        self.limit = limit
        super().__init__(
            f"AI rate limit exceeded ({limit} requests per hour). Please retry in {retry_after} seconds."
        )


def enforce_ai_rate_limit(key: str) -> None:
    """Check and record an AI request against the configured hourly rate limit."""
    settings = get_settings()
    limit = settings.AI_RATE_LIMIT_PER_HOUR
    window = settings.AI_RATE_LIMIT_WINDOW_SECONDS
    retry_after = ai_rate_limiter.retry_after(key, limit, window)
    if retry_after is not None:
        raise AIRateLimitError(retry_after=retry_after, limit=limit)
    ai_rate_limiter.hit(key, window)


class AIService:
    """
    Facade and Adapter for AI Provider operations.
    Delegates to an AIProviderChain constructed by AIProviderFactory.
    """

    def __init__(self):
        self.chain: AIProviderChain = AIProviderFactory.create_chain()
        self.groq_key = os.getenv("GROQ_API_KEY")
        self.gemini_key = os.getenv("GEMINI_API_KEY")
        
        # Expose properties for backward compatibility with main.py checks
        primary = self.chain.primary_provider
        self.active_provider = primary.name if primary.name != "mock" else None
        self.groq_client = getattr(primary, "_client", None) if primary.name == "groq" else None
        self.gemini_model = getattr(primary, "_model", None) if primary.name == "gemini" else None
        # Report the models actually configured for the providers (not hard-coded names)
        settings = get_settings()
        self.groq_model_name = settings.AI_MODEL_GROQ
        self.gemini_model_name = settings.AI_MODEL_GEMINI
        names = [p.name for p in self.chain.providers]
        self.groq_enabled = "groq" in names
        self.gemini_enabled = "gemini" in names

    def generate_response(self, prompt: str, context: Optional[str] = None) -> str:
        """Generate AI response through provider strategy chain."""
        return self.chain.execute("generate_response", prompt, context)

    async def generate_response_async(
        self,
        prompt: str,
        context: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> str:
        """Generate AI response asynchronously with a hard timeout (FR-AI-09)."""
        effective_timeout = (
            timeout if timeout is not None else float(get_settings().AI_REQUEST_TIMEOUT_SECONDS)
        )
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self.generate_response, prompt, context),
                timeout=effective_timeout,
            )
        except asyncio.TimeoutError as exc:
            logger.warning(f"⏱️ AI request timed out after {effective_timeout}s")
            raise AITimeoutError(
                f"AI request timed out after {int(effective_timeout)} seconds. Please try again."
            ) from exc

    async def generate_chat_conversation_async(
        self,
        topic: str,
        difficulty: str = "intermediate",
        num_exchanges: int = 3,
        timeout: Optional[float] = None,
    ) -> List[Dict[str, str]]:
        """Generate an educational chat conversation asynchronously with a timeout (FR-AI-09)."""
        effective_timeout = (
            timeout if timeout is not None else float(get_settings().AI_REQUEST_TIMEOUT_SECONDS)
        )
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    self.generate_chat_conversation,
                    topic,
                    difficulty,
                    num_exchanges,
                ),
                timeout=effective_timeout,
            )
        except asyncio.TimeoutError as exc:
            logger.warning(f"⏱️ AI chat creation timed out after {effective_timeout}s")
            raise AITimeoutError(
                f"AI request timed out after {int(effective_timeout)} seconds. Please try again."
            ) from exc

    def generate_chat_conversation(
        self,
        topic: str,
        difficulty: str = "intermediate",
        num_exchanges: int = 3
    ) -> List[Dict[str, str]]:
        """Generate an educational chat conversation on a topic."""
        prompt = f"""Generate an educational conversation about {topic} at {difficulty} difficulty level.

Create {num_exchanges} question-answer exchanges that:
1. Start with fundamentals and build up complexity
2. Include practical examples
3. Encourage deeper understanding

Format each exchange as:
Q: [Student question]
A: [Expert answer]"""

        text_resp = self.generate_response(prompt)
        return self._parse_conversation(text_resp)

    def _parse_conversation(self, text: str) -> List[Dict[str, str]]:
        """Parse AI-generated conversation into structured format."""
        messages = []
        lines = text.split('\n')
        current_q = None
        current_a = []

        for line in lines:
            line = line.strip()
            if line.startswith('Q:'):
                if current_q and current_a:
                    messages.append({"role": "user", "content": current_q})
                    messages.append({"role": "assistant", "content": ' '.join(current_a)})
                    current_a = []
                current_q = line[2:].strip()
            elif line.startswith('A:'):
                current_a.append(line[2:].strip())
            elif current_q and line:
                current_a.append(line)

        if current_q and current_a:
            messages.append({"role": "user", "content": current_q})
            messages.append({"role": "assistant", "content": ' '.join(current_a)})

        return messages if messages else self._demo_conversation("the topic", "intermediate")

    def _demo_conversation(self, topic: str, difficulty: str) -> List[Dict[str, str]]:
        """Generate demo conversation fallback."""
        return [
            {"role": "user", "content": f"Can you explain {topic} to me?"},
            {"role": "assistant", "content": f"I'd be happy to explain {topic}! Configure your Groq/Gemini API key for live AI answers."},
            {"role": "user", "content": f"What are the key concepts in {topic}?"},
            {"role": "assistant", "content": f"Key concepts of {topic} will be outlined here when live AI is connected."}
        ]

    def generate_exam_questions(
        self,
        topic: str,
        difficulty: str = "intermediate",
        num_questions: int = 5,
        language: str = "English"
    ) -> List[Dict[str, Any]]:
        """Generate exam questions using provider chain."""
        logger.info(f"📝 Generating exam: topic='{topic}', difficulty='{difficulty}', questions={num_questions}, language='{language}'")
        
        language_instruction = f"\nWrite all content in {language} language." if language != "English" else ""
        prompt = f"""Create {num_questions} {difficulty} level exam questions about {topic}.{language_instruction}

{self.QUIZ_FORMAT}"""
        return self._valid_questions(prompt, num_questions, topic)

    QUIZ_FORMAT = """Use exactly this format for every question:
Question 1: [your question text]
A) [option A]
B) [option B]
C) [option C]
D) [option D]
Correct: [one letter: A, B, C or D]
Explanation: [why that option is correct]

Rules: exactly four different options, exactly ONE correct answer, and the explanation
must support the letter you give."""

    def _valid_questions(self, prompt: str, num_questions: int, demo_topic: str) -> List[Dict[str, Any]]:
        """
        Ask the AI, keep only questions that pass validation (S7), retry once if none do.

        With no live AI (demo mode) the demo exam is returned; with a live AI that keeps
        producing unusable output we raise instead of showing fake questions as real.
        """
        demo_mode = self.active_provider is None
        for attempt in (1, 2):
            parsed = self._parse_exam_questions(self.generate_response(prompt))
            if parsed:
                if len(parsed) < num_questions:
                    logger.warning("AI gave %d valid questions, %d requested", len(parsed), num_questions)
                return parsed[:num_questions]
            if demo_mode:
                break
            logger.warning("AI quiz attempt %d produced no valid questions", attempt)
        if demo_mode:
            return self._demo_exam(demo_topic, num_questions)
        raise QuizGenerationError(
            "The AI could not produce a valid quiz this time. Please try again."
        )

    _QUESTION_LINE = re.compile(
        r"^\W*(?:\d+[.)]\s*)?(?:question|\u09aa\u09cd\u09b0\u09b6\u09cd\u09a8|\u0938\u0935\u093e\u0932|pregunta|frage)\s*\d*\s*[:\u0964]",
        re.IGNORECASE,
    )
    _OPTION_LINE = re.compile(r"^[\(\[]?[A-Da-d\u0995\u0996\u0997\u0998][\)\.]\s*")
    _ANSWER_LINE = re.compile(r"^\W*(?:correct(?:\s+answer)?|answer|\u09b8\u09a0\u09bf\u0995(?:\s+\u0989\u09a4\u09cd\u09a4\u09b0)?|\u0989\u09a4\u09cd\u09a4\u09b0)\s*[:\u0964]?", re.IGNORECASE)
    _EXPLANATION_LINE = re.compile(r"^\W*(?:explanation|\u09ac\u09cd\u09af\u09be\u0996\u09cd\u09af\u09be|\u0935\u094d\u092f\u093e\u0916\u094d\u092f\u093e)\s*[:\u0964]", re.IGNORECASE)

    def _parse_exam_questions(self, text: str) -> List[Dict[str, Any]]:
        """
        Parse raw AI output into validated exam questions (S7).

        Questions that fail validation (not exactly 4 distinct options, no single
        correct answer, explanation contradicting the key, duplicates) are dropped
        and logged. Returns [] when nothing valid was produced; callers decide
        whether to retry or fall back to the demo exam.
        """
        candidates: List[Dict[str, Any]] = []
        current: Dict[str, Any] = {}
        question_lines: List[str] = []

        def finish() -> None:
            if current and (current.get("question") or question_lines):
                if question_lines and not current.get("options"):
                    current["question"] = " ".join(question_lines).strip()
                candidates.append(dict(current))

        for line in text.split("\n"):
            line = line.strip()
            if not line:
                continue

            if self._QUESTION_LINE.match(line):
                finish()
                q_text = re.split(r"[:\u0964]", line, maxsplit=1)[1].strip()
                current = {"question": q_text, "options": []}
                question_lines = [q_text] if q_text else []
            elif not current:
                continue
            elif self._EXPLANATION_LINE.match(line):
                current["explanation"] = re.split(r"[:\u0964]", line, maxsplit=1)[1].strip()
            elif self._OPTION_LINE.match(line):
                if question_lines and not current["options"]:
                    current["question"] = " ".join(question_lines).strip()
                current["options"].append(self._OPTION_LINE.sub("", line).strip())
            elif self._ANSWER_LINE.match(line):
                current["correct_raw"] = self._ANSWER_LINE.sub("", line, count=1).strip()
            elif not current["options"]:
                question_lines.append(line)  # wrapped question text
            elif current.get("explanation") is not None:
                current["explanation"] += " " + line  # wrapped explanation text

        finish()

        valid, rejected = validate_questions(candidates)
        for position, reasons in rejected:
            logger.warning("Rejected AI question #%d: %s", position + 1, "; ".join(reasons))
        return valid

    def _demo_exam(self, topic: str, num_questions: int) -> List[Dict[str, Any]]:
        return [
            {
                "question": f"Sample question {i+1} about {topic}?",
                "options": ["Option A (Demo)", "Option B (Demo)", "Option C (Demo)", "Option D (Demo)"],
                "correct": "A",
                "explanation": "This is a demo question. Enable AI for real adaptive exams!"
            }
            for i in range(min(num_questions, 3))
        ]

    async def generate_study_notes(self, text: str) -> str:
        prompt = f"Generate comprehensive study notes for:\n\n{text[:3000]}"
        return self.generate_response(prompt)

    async def generate_summary(self, text: str) -> str:
        return self.chain.execute("summarize_text", text)

    NOT_IN_DOCUMENT = "I couldn't find that in this document."

    @staticmethod
    def select_relevant_passages(
        question: str, passages: List[Dict[str, Any]], limit: int = 3
    ) -> List[Dict[str, Any]]:
        """Rank passages ({"page", "text"}) by how many distinct question words they contain."""
        import re

        stop = {"the", "and", "what", "which", "who", "how", "why", "when", "where", "does",
                "that", "this", "with", "from", "for", "are", "was", "were", "about", "into",
                "can", "you", "tell", "explain", "please", "document"}
        words = {w for w in re.findall(r"\w+", question.lower()) if len(w) > 2 and w not in stop}
        scored = []
        for idx, passage in enumerate(passages):
            low = passage["text"].lower()
            score = sum(1 for w in words if w in low)
            if score:
                scored.append((-score, idx))
        scored.sort()
        return [passages[idx] for _, idx in scored[:limit]]

    @staticmethod
    def select_relevant_chunks(question: str, chunks: List[str], limit: int = 3) -> List[str]:
        """Same ranking for plain text chunks."""
        picked = AIService.select_relevant_passages(
            question, [{"page": None, "text": c} for c in chunks], limit
        )
        return [p["text"] for p in picked]

    @staticmethod
    def _split_used(answer: str, count: int) -> tuple[str, Optional[List[int]]]:
        """Remove the trailing 'USED: 1, 3' line; return (answer, 0-based indexes or None)."""
        import re

        match = re.search(r"\n?\s*USED:\s*([^\n]*)\s*$", answer, re.IGNORECASE)
        if not match:
            return answer.strip(), None
        clean = answer[: match.start()].strip()
        numbers = [int(n) for n in re.findall(r"\d+", match.group(1))]
        return clean, [n - 1 for n in numbers if 1 <= n <= count]

    @staticmethod
    def _citation(passage: Dict[str, Any]) -> Dict[str, Any]:
        snippet = " ".join(passage["text"].split())
        if len(snippet) > 200:
            snippet = snippet[:200].rstrip() + "…"
        return {"page": passage.get("page"), "excerpt": snippet}

    async def answer_document_question(
        self, question: str, passages: List[Dict[str, Any]]
    ) -> tuple[str, bool, List[Dict[str, Any]]]:
        """
        FR-DOC-07 + S5: answer using only the document and say where it came from.

        Returns (answer, grounded, citations) where each citation is
        {"page": int | None, "excerpt": str}.
        """
        relevant = self.select_relevant_passages(question, passages)
        if not relevant:
            return self.NOT_IN_DOCUMENT, False, []
        labelled = []
        for number, passage in enumerate(relevant, start=1):
            where = f" - page {passage['page']}" if passage.get("page") else ""
            labelled.append(f"[Excerpt {number}{where}]\n{passage['text']}")
        excerpts = "\n\n---\n\n".join(labelled)
        prompt = (
            "Answer the student's question using ONLY the document excerpts below. "
            f"If the excerpts do not contain the answer, reply exactly: {self.NOT_IN_DOCUMENT}\n"
            "Be concise and answer in the language of the question. "
            "On the very last line write 'USED:' followed by the numbers of the excerpts "
            "you used, for example 'USED: 1, 3'.\n\n"
            f"DOCUMENT EXCERPTS:\n{excerpts[:9000]}\n\nQUESTION: {question}"
        )
        raw = (await self.generate_response_async(prompt)).strip()
        answer, used = self._split_used(raw, len(relevant))
        if answer.startswith(self.NOT_IN_DOCUMENT):
            return answer, False, []
        chosen = relevant if used is None else [relevant[i] for i in dict.fromkeys(used)]
        citations: List[Dict[str, Any]] = []
        seen = set()
        for passage in chosen:
            key = passage.get("page") if passage.get("page") else id(passage)
            if key in seen:
                continue
            seen.add(key)
            citations.append(self._citation(passage))
        return answer, True, citations

    async def generate_important_topics(self, text: str, max_topics: int = 10) -> List[str]:
        """FR-DOC-05: key topics of a document as a list, separate from the summary."""
        prompt = (
            f"List the {max_topics} most important topics covered in this document. "
            "Reply with ONLY a JSON array of short topic names (2-6 words each), "
            f"no explanations.\n\n{text[:6000]}"
        )
        raw = await self.generate_response_async(prompt)
        topics = self._parse_topic_list(raw, max_topics)
        return topics if topics else ["Key concepts (connect Groq/Gemini for live topic extraction)"]

    @staticmethod
    def _parse_topic_list(raw: str, max_topics: int = 10) -> List[str]:
        """Parse a JSON array reply, or fall back to bullet/numbered lines."""
        import json
        import re

        raw = (raw or "").strip()
        items: List[Any] = []
        match = re.search(r"\[.*\]", raw, re.DOTALL)
        if match:
            try:
                loaded = json.loads(match.group(0))
                if isinstance(loaded, list):
                    items = loaded
            except ValueError:
                items = []
        if not items:
            for line in raw.splitlines():
                cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip(" *_`\"")
                if cleaned and cleaned != line.strip() and len(cleaned) <= 120:
                    items.append(cleaned)
        topics: List[str] = []
        for item in items:
            name = str(item).strip()
            if name and name.lower() not in (t.lower() for t in topics):
                topics.append(name)
        return topics[:max_topics]

    async def generate_quiz_from_text(self, text: str, num_questions: int = 5) -> List[Dict[str, Any]]:
        prompt = (
            f"Create {num_questions} multiple-choice exam questions from this document.\n\n"
            f"{self.QUIZ_FORMAT}\n\nDOCUMENT:\n{text[:3000]}"
        )
        return await asyncio.to_thread(self._valid_questions, prompt, num_questions, "this document")
