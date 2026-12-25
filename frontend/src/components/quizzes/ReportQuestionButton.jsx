import React, { useId, useState } from "react";
import { FlagIcon } from "@heroicons/react/24/outline";
import { apiService } from "../../services/apiService";

const REASONS = [
  { value: "wrong_answer", label: "The marked answer is wrong" },
  { value: "unclear", label: "The question is unclear" },
  { value: "typo", label: "Typo or formatting problem" },
  { value: "other", label: "Something else" },
];

// "Report a wrong question" (M6). Used on practice-test and quiz questions.
// source: "practice" (sourceId = exam id, questionId = question index)
//      or "quiz"     (sourceId = quiz id, questionId = question id).
function ReportQuestionButton({ source, sourceId, questionId, className = "" }) {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("wrong_answer");
  const [comment, setComment] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [sent, setSent] = useState(false);
  const formId = useId();

  if (!sourceId || questionId === undefined || questionId === null) return null;

  if (sent) {
    return (
      <p role="status" className={`text-xs font-medium text-green-700 ${className}`}>
        Thanks — reported for review.
      </p>
    );
  }

  const submit = async (event) => {
    event.preventDefault();
    if (reason === "other" && !comment.trim()) {
      setError("Please say what is wrong.");
      return;
    }
    setSending(true);
    setError(null);
    try {
      await apiService.reportQuestion({
        source,
        source_id: String(sourceId),
        question_id: String(questionId),
        reason,
        comment: comment.trim(),
      });
      setSent(true);
    } catch (err) {
      setError(err.message || "Could not send the report.");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className={className}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls={formId}
        className="inline-flex items-center gap-1 text-xs font-medium text-gray-500 hover:text-red-700"
      >
        <FlagIcon className="w-4 h-4" aria-hidden="true" />
        Report a wrong question
      </button>
      {open && (
        <form
          id={formId}
          onSubmit={submit}
          className="mt-2 p-3 rounded-lg border border-gray-200 bg-white text-left space-y-2"
        >
          <fieldset className="space-y-1">
            <legend className="text-sm font-semibold text-gray-800 mb-1">What is wrong?</legend>
            {REASONS.map((r) => (
              <label key={r.value} className="flex items-center gap-2 text-sm text-gray-700">
                <input
                  type="radio"
                  name={`${formId}-reason`}
                  value={r.value}
                  checked={reason === r.value}
                  onChange={() => setReason(r.value)}
                />
                {r.label}
              </label>
            ))}
          </fieldset>
          <label className="block text-sm text-gray-700">
            Details {reason === "other" ? "" : "(optional)"}
            <textarea
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={500}
              rows={2}
              className="mt-1 w-full rounded-lg border border-gray-300 p-2 text-sm"
            />
          </label>
          {error && (
            <p role="alert" className="text-sm text-red-700">
              {error}
            </p>
          )}
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={sending}
              className="px-3 py-1.5 rounded-lg bg-red-600 text-white text-sm font-semibold hover:bg-red-700 disabled:opacity-60"
            >
              {sending ? "Sending…" : "Send report"}
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="px-3 py-1.5 rounded-lg border border-gray-300 text-sm text-gray-700 hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

export default ReportQuestionButton;
