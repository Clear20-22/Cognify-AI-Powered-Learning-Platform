import React, { useCallback, useEffect, useRef, useState } from "react";
import { ClockIcon } from "@heroicons/react/24/outline";
import { apiService } from "../../services/apiService";
import { formatCountdown, useQuizTimer } from "../../hooks/useQuizTimer";
import { DIFFICULTY_STYLES } from "./format";
import ReportQuestionButton from "./ReportQuestionButton";

const SAVE_DELAY_MS = 800;

// Student: take a timed quiz (FR-QZ-04). Answers are saved as they are chosen, and the attempt
// is submitted automatically when the countdown reaches zero. The server also closes attempts
// that run out of time, using the answers saved so far.
function QuizTake({ attempt, onFinished }) {
  const [answers, setAnswers] = useState(attempt.saved_answers || {});
  const [submitting, setSubmitting] = useState(false);
  const [saveState, setSaveState] = useState("saved"); // saved | saving | error
  const [error, setError] = useState(null);
  const answersRef = useRef(answers);
  const submittedRef = useRef(false);
  const saveTimer = useRef(null);

  const submit = useCallback(async (auto = false) => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    clearTimeout(saveTimer.current);
    setSubmitting(true);
    setError(null);
    try {
      const result = await apiService.submitQuizAttempt(attempt.id, answersRef.current);
      onFinished(result);
    } catch (err) {
      submittedRef.current = false;
      setSubmitting(false);
      setError(
        auto
          ? `Time is up, but submitting failed (${err.message}). Your saved answers will still be graded — try again to include the latest ones.`
          : err.message
      );
    }
  }, [attempt.id, onFinished]);

  const secondsLeft = useQuizTimer(attempt.expires_at, attempt.server_time, () => submit(true));

  // Warn before closing the tab while the quiz is running
  useEffect(() => {
    const warn = (event) => {
      if (submittedRef.current) return;
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      clearTimeout(saveTimer.current);
    };
  }, []);

  const choose = (questionId, optionIndex) => {
    if (submittedRef.current) return;
    const next = { ...answersRef.current, [questionId]: optionIndex };
    answersRef.current = next;
    setAnswers(next);
    setSaveState("saving");
    clearTimeout(saveTimer.current);
    saveTimer.current = setTimeout(async () => {
      try {
        const saved = await apiService.saveQuizAnswers(attempt.id, answersRef.current);
        if (saved.status === "submitted") {
          // The server closed the attempt (time ran out)
          submittedRef.current = true;
          onFinished(saved);
          return;
        }
        setSaveState("saved");
      } catch {
        setSaveState("error");
      }
    }, SAVE_DELAY_MS);
  };

  const questions = attempt.questions || [];
  const answered = questions.filter((q) => answers[q.id] !== undefined).length;
  const lowTime = secondsLeft !== null && secondsLeft <= 60;

  const handleSubmit = () => {
    const unanswered = questions.length - answered;
    if (unanswered > 0 && !window.confirm(`${unanswered} question${unanswered === 1 ? " is" : "s are"} unanswered. Submit anyway?`)) {
      return;
    }
    submit(false);
  };

  return (
    <div className="max-w-3xl">
      <div className="sticky top-0 z-30 -mx-6 px-6 py-3 bg-gray-50/95 backdrop-blur border-b border-gray-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-gray-900">{attempt.quiz_title}</h2>
          <p className="text-sm text-gray-600">
            {answered}/{questions.length} answered ·{" "}
            <span aria-live="polite">
              {saveState === "saving" ? "Saving…" : saveState === "error" ? "Not saved — check your connection" : "All changes saved"}
            </span>
          </p>
        </div>
        <div
          role="timer"
          aria-label={`Time left ${formatCountdown(secondsLeft)}`}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl font-mono text-lg font-bold ${
            lowTime ? "bg-red-100 text-red-700 animate-pulse" : "bg-white border border-gray-200 text-gray-900"
          }`}
        >
          <ClockIcon className="w-5 h-5" aria-hidden="true" />
          {formatCountdown(secondsLeft)}
        </div>
      </div>
      {lowTime && secondsLeft > 0 && (
        <p role="alert" className="mt-3 text-sm font-medium text-red-700">
          Less than a minute left — the quiz will be submitted automatically.
        </p>
      )}

      <ol className="mt-6 space-y-4">
        {questions.map((q, index) => (
          <li key={q.id}>
            <fieldset className="bg-white rounded-xl border border-gray-200 p-5" disabled={submitting}>
              <legend className="sr-only">Question {index + 1}</legend>
              <div className="flex flex-wrap items-center gap-2 mb-2 text-xs">
                <span className="font-semibold text-gray-500">Q{index + 1}</span>
                <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">{q.topic}</span>
                <span className={`px-2 py-0.5 rounded-full capitalize ${DIFFICULTY_STYLES[q.difficulty]}`}>{q.difficulty}</span>
              </div>
              <p className="font-medium text-gray-900 whitespace-pre-wrap">{q.text}</p>
              <div className="mt-3 space-y-2">
                {q.options.map((option, oIndex) => {
                  const checked = answers[q.id] === oIndex;
                  return (
                    <label key={oIndex}
                      className={`flex items-center gap-3 px-3 py-2 rounded-lg border cursor-pointer ${
                        checked ? "border-red-500 bg-red-50" : "border-gray-200 hover:bg-gray-50"
                      }`}>
                      <input type="radio" name={q.id} checked={checked} onChange={() => choose(q.id, oIndex)} />
                      <span className="text-gray-800">{String.fromCharCode(65 + oIndex)}. {option}</span>
                    </label>
                  );
                })}
              </div>
              <ReportQuestionButton source="quiz" sourceId={attempt.quiz_id} questionId={q.id} className="mt-3" />
            </fieldset>
          </li>
        ))}
      </ol>

      {error && (
        <div role="alert" className="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">{error}</div>
      )}
      <button type="button" onClick={handleSubmit} disabled={submitting}
        className="mt-6 px-6 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700 disabled:opacity-60">
        {submitting ? "Submitting…" : "Submit quiz"}
      </button>
    </div>
  );
}

export default QuizTake;
