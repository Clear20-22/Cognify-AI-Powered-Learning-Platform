import React from "react";
import { CheckCircleIcon, XCircleIcon } from "@heroicons/react/24/solid";
import { DIFFICULTY_STYLES, formatDateTime } from "./format";
import ReportQuestionButton from "./ReportQuestionButton";

const barColor = (accuracy) =>
  accuracy >= 80 ? "bg-green-500" : accuracy >= 60 ? "bg-yellow-500" : "bg-red-500";

// Score, topic-wise performance (FR-QZ-09) and — once the quiz has closed — every answer.
// canReport: show "Report a wrong question" (M6) on each answer; off for a teacher's view.
function AttemptResult({ attempt, heading = "Your result", quizEndAt = null, canReport = true }) {
  return (
    <div className="space-y-6">
      <section className="bg-white rounded-xl border border-gray-200 p-6">
        <h2 className="text-2xl font-bold text-gray-900">{heading}</h2>
        <p className="text-gray-600">{attempt.quiz_title}</p>
        <div className="mt-4 flex flex-wrap items-end gap-6">
          <p className="text-5xl font-bold text-gray-900">{attempt.percent}%</p>
          <p className="text-gray-700 pb-1">
            {attempt.correct} of {attempt.total} correct
            {attempt.submitted_at && ` · submitted ${formatDateTime(attempt.submitted_at)}`}
          </p>
        </div>
        {attempt.auto_submitted && (
          <p className="mt-3 text-sm text-orange-700">Time ran out, so this attempt was submitted automatically.</p>
        )}
      </section>

      {attempt.topic_scores?.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-6">
          <h3 className="text-lg font-bold text-gray-900 mb-4">Performance by topic</h3>
          <ul className="space-y-3">
            {attempt.topic_scores.map((t) => (
              <li key={t.topic}>
                <div className="flex justify-between text-sm mb-1">
                  <span className="font-medium text-gray-800">{t.topic}</span>
                  <span className="text-gray-700">{t.correct}/{t.total} · {t.accuracy}%</span>
                </div>
                <div className="h-2 bg-gray-100 rounded-full overflow-hidden" role="progressbar"
                  aria-label={`${t.topic} accuracy`} aria-valuenow={t.accuracy} aria-valuemin={0} aria-valuemax={100}>
                  <div className={`h-full ${barColor(t.accuracy)}`} style={{ width: `${t.accuracy}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {attempt.results ? (
        <section className="space-y-3">
          <h3 className="text-lg font-bold text-gray-900">Answers</h3>
          {attempt.results.map((r, index) => (
            <div key={r.id} className="bg-white rounded-xl border border-gray-200 p-5">
              <div className="flex items-start gap-3">
                {r.is_correct ? (
                  <CheckCircleIcon className="w-6 h-6 text-green-600 shrink-0" aria-label="Correct" />
                ) : (
                  <XCircleIcon className="w-6 h-6 text-red-600 shrink-0" aria-label="Wrong" />
                )}
                <div className="flex-1">
                  <div className="flex flex-wrap items-center gap-2 mb-1 text-xs">
                    <span className="font-semibold text-gray-500">Q{index + 1}</span>
                    <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">{r.topic}</span>
                    <span className={`px-2 py-0.5 rounded-full capitalize ${DIFFICULTY_STYLES[r.difficulty]}`}>{r.difficulty}</span>
                  </div>
                  <p className="font-medium text-gray-900 whitespace-pre-wrap">{r.text}</p>
                  <ul className="mt-2 space-y-1 text-sm">
                    {r.options.map((option, oIndex) => {
                      const isCorrect = oIndex === r.correct_index;
                      const isChosen = oIndex === r.your_index;
                      return (
                        <li key={oIndex} className={`px-3 py-1.5 rounded-lg ${
                          isCorrect ? "bg-green-50 text-green-800 font-medium"
                            : isChosen ? "bg-red-50 text-red-800" : "text-gray-700"
                        }`}>
                          {String.fromCharCode(65 + oIndex)}. {option}
                          {isCorrect && " — correct answer"}
                          {isChosen && !isCorrect && " — your answer"}
                        </li>
                      );
                    })}
                  </ul>
                  {r.your_index == null && <p className="mt-1 text-sm text-gray-500">Not answered</p>}
                  {r.explanation && <p className="mt-2 text-sm text-gray-600">{r.explanation}</p>}
                  {canReport && (
                    <ReportQuestionButton source="quiz" sourceId={attempt.quiz_id} questionId={r.id} className="mt-2" />
                  )}
                </div>
              </div>
            </div>
          ))}
        </section>
      ) : (
        <p className="text-sm text-gray-600">
          Correct answers will be shown after the quiz closes
          {quizEndAt ? ` (${formatDateTime(quizEndAt)})` : ""}.
        </p>
      )}
    </div>
  );
}

export default AttemptResult;
