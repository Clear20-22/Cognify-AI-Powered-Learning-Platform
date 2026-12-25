import React, { useEffect, useState } from "react";
import { apiService } from "../../services/apiService";
import AttemptResult from "./AttemptResult";
import {
  DIFFICULTY_STYLES,
  WINDOW_STYLES,
  formatDateTime,
  fromLocalInput,
  toLocalInput,
} from "./format";

// Teacher: one quiz — publish window (FR-QZ-03), questions with answers, student attempts.
function QuizManage({ quiz, onBack, onEdit, onChanged, onDeleted }) {
  const [attempts, setAttempts] = useState([]);
  const [openAttempt, setOpenAttempt] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [times, setTimes] = useState(() => {
    const start = quiz.start_at ? new Date(quiz.start_at) : new Date();
    const end = quiz.end_at ? new Date(quiz.end_at) : new Date(start.getTime() + 24 * 3600 * 1000);
    return { start: toLocalInput(start), end: toLocalInput(end) };
  });

  useEffect(() => {
    if (quiz.status !== "published") return;
    apiService
      .listQuizAttempts(quiz.id)
      .then((data) => setAttempts(data.attempts || []))
      .catch((err) => setError(err.message));
  }, [quiz.id, quiz.status]);

  const publish = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onChanged(await apiService.publishQuiz(quiz.id, fromLocalInput(times.start), fromLocalInput(times.end)));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    const count = quiz.attempt_count || 0;
    if (!window.confirm(`Delete "${quiz.title}" and its ${count} attempt${count === 1 ? "" : "s"}? This cannot be undone.`)) return;
    setBusy(true);
    try {
      await apiService.deleteQuiz(quiz.id);
      onDeleted(quiz.id);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  const viewAttempt = async (attemptId) => {
    try {
      setOpenAttempt(await apiService.getQuizAttempt(attemptId));
    } catch (err) {
      setError(err.message);
    }
  };

  if (openAttempt) {
    return (
      <div className="max-w-4xl">
        <button type="button" onClick={() => setOpenAttempt(null)}
          className="text-sm font-medium text-red-700 hover:text-red-800 mb-4">
          ← Back to {quiz.title}
        </button>
        <AttemptResult attempt={openAttempt} heading={openAttempt.student_name || "Student"} canReport={false} />
      </div>
    );
  }

  const status = WINDOW_STYLES[quiz.window_status];
  return (
    <div className="max-w-5xl space-y-6">
      <div>
        <button type="button" onClick={onBack} className="text-sm font-medium text-red-700 hover:text-red-800">
          ← All quizzes
        </button>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <h2 className="text-3xl font-bold text-gray-900">{quiz.title}</h2>
              <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${status.className}`}>{status.label}</span>
            </div>
            <p className="text-gray-600 mt-1">
              {quiz.course_title} · {quiz.question_count} questions · {quiz.duration_minutes} min ·{" "}
              {quiz.max_attempts} attempt{quiz.max_attempts === 1 ? "" : "s"}
            </p>
            {quiz.description && <p className="text-gray-700 mt-2 whitespace-pre-wrap">{quiz.description}</p>}
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={onEdit}
              className="px-4 py-2 border border-gray-300 rounded-xl font-medium text-gray-700 hover:bg-gray-50">
              Edit
            </button>
            <button type="button" onClick={remove} disabled={busy}
              className="px-4 py-2 border border-red-300 rounded-xl font-medium text-red-700 hover:bg-red-50 disabled:opacity-60">
              Delete
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">{error}</div>
      )}

      {/* FR-QZ-03 publish window */}
      <form onSubmit={publish} className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        <h3 className="text-lg font-bold text-gray-900">
          {quiz.status === "published" ? "Quiz window" : "Publish to enrolled students"}
        </h3>
        {quiz.status === "published" && (
          <p className="text-sm text-gray-600">
            Open from {formatDateTime(quiz.start_at)} to {formatDateTime(quiz.end_at)}. Change the times to extend or move it.
          </p>
        )}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="quiz-start" className="block text-sm font-medium text-gray-700 mb-1">Opens</label>
            <input id="quiz-start" type="datetime-local" required value={times.start}
              onChange={(e) => setTimes((w) => ({ ...w, start: e.target.value }))}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
          </div>
          <div>
            <label htmlFor="quiz-end" className="block text-sm font-medium text-gray-700 mb-1">Closes</label>
            <input id="quiz-end" type="datetime-local" required value={times.end}
              onChange={(e) => setTimes((w) => ({ ...w, end: e.target.value }))}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg" />
          </div>
        </div>
        <button type="submit" disabled={busy || !quiz.question_count}
          className="px-5 py-2 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700 disabled:opacity-60">
          {quiz.status === "published" ? "Update window" : "Publish"}
        </button>
        {!quiz.question_count && <p className="text-sm text-gray-600">Add at least one question first.</p>}
      </form>

      {quiz.status === "published" && (
        <section className="bg-white rounded-xl border border-gray-200 p-6">
          <h3 className="text-lg font-bold text-gray-900 mb-1">Attempts</h3>
          <p className="text-sm text-gray-600 mb-4">
            {quiz.attempt_count} submitted by {quiz.student_count} student{quiz.student_count === 1 ? "" : "s"}
            {quiz.average_percent != null && ` · class average ${quiz.average_percent}%`}
          </p>
          {attempts.length === 0 ? (
            <p className="text-sm text-gray-500">No attempts yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-600 border-b">
                    <th className="py-2 pr-4 font-medium">Student</th>
                    <th className="py-2 pr-4 font-medium">Score</th>
                    <th className="py-2 pr-4 font-medium">Submitted</th>
                    <th className="py-2 font-medium"><span className="sr-only">Details</span></th>
                  </tr>
                </thead>
                <tbody>
                  {attempts.map((a) => (
                    <tr key={a.id} className="border-b last:border-0">
                      <td className="py-2 pr-4 text-gray-900">{a.student_name || "Student"}</td>
                      <td className="py-2 pr-4">
                        {a.status === "submitted" ? `${a.correct}/${a.total} (${a.percent}%)` : "In progress"}
                      </td>
                      <td className="py-2 pr-4 text-gray-600">
                        {a.submitted_at ? formatDateTime(a.submitted_at) : "—"}
                        {a.auto_submitted && <span className="ml-2 text-xs text-orange-700">auto-submitted</span>}
                      </td>
                      <td className="py-2 text-right">
                        {a.status === "submitted" && (
                          <button type="button" onClick={() => viewAttempt(a.id)}
                            className="text-red-700 font-medium hover:text-red-800">
                            View
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <section className="space-y-3">
        <h3 className="text-lg font-bold text-gray-900">Questions</h3>
        {(quiz.questions || []).map((q, index) => (
          <div key={q.id} className="bg-white rounded-xl border border-gray-200 p-5">
            <div className="flex flex-wrap items-center gap-2 mb-2 text-xs">
              <span className="font-semibold text-gray-500">Q{index + 1}</span>
              <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">{q.topic}</span>
              <span className={`px-2 py-0.5 rounded-full capitalize ${DIFFICULTY_STYLES[q.difficulty]}`}>{q.difficulty}</span>
            </div>
            <p className="font-medium text-gray-900 whitespace-pre-wrap">{q.text}</p>
            <ol className="mt-3 space-y-1">
              {q.options.map((option, oIndex) => (
                <li key={oIndex}
                  className={`px-3 py-2 rounded-lg text-sm ${
                    oIndex === q.correct_index ? "bg-green-50 text-green-800 font-medium" : "text-gray-700"
                  }`}>
                  {String.fromCharCode(65 + oIndex)}. {option}
                  {oIndex === q.correct_index && <span className="sr-only"> (correct)</span>}
                </li>
              ))}
            </ol>
            {q.explanation && <p className="mt-2 text-sm text-gray-600">{q.explanation}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}

export default QuizManage;
