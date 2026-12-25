import React, { useCallback, useEffect, useState } from "react";
import { apiService } from "../../services/apiService";
import { formatDateTime } from "./format";

const REASON_LABELS = {
  wrong_answer: "Marked answer is wrong",
  unclear: "Unclear question",
  typo: "Typo or formatting",
  other: "Something else",
};

const STATUS_STYLES = {
  open: "bg-yellow-100 text-yellow-800",
  resolved: "bg-green-100 text-green-800",
  dismissed: "bg-gray-100 text-gray-700",
};

// Teacher/admin review of "Report a wrong question" reports (M6). Teachers see reports on
// their own quizzes; admins see all, including AI practice-test questions.
function ReportedQuestions({ onBack }) {
  const [status, setStatus] = useState("open");
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notes, setNotes] = useState({});
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiService.listQuestionReports(status);
      setReports(data?.reports || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  const review = async (report, next) => {
    setBusyId(report.id);
    setError(null);
    try {
      await apiService.reviewQuestionReport(report.id, next, notes[report.id] || "");
      setReports((current) => current.filter((r) => r.id !== report.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="max-w-4xl">
      <button type="button" onClick={onBack} className="text-sm font-medium text-red-700 hover:text-red-800 mb-4">
        ← All quizzes
      </button>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-3xl font-bold text-gray-900 mb-1">Reported questions</h2>
          <p className="text-gray-600">Questions students flagged as wrong or unclear.</p>
        </div>
        <label className="text-sm text-gray-700">
          Show{" "}
          <select value={status} onChange={(e) => setStatus(e.target.value)}
            className="ml-1 rounded-lg border border-gray-300 px-2 py-1">
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </label>
      </div>

      {error && (
        <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">{error}</div>
      )}
      {loading ? (
        <div className="flex items-center justify-center py-16">
          <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-red-600" aria-label="Loading"></div>
        </div>
      ) : reports.length === 0 ? (
        <p className="text-center text-gray-600 py-16">No {status} reports.</p>
      ) : (
        <ul className="space-y-3">
          {reports.map((report) => (
            <li key={report.id} className="bg-white rounded-xl border border-gray-200 p-5">
              <div className="flex flex-wrap items-center gap-2 text-xs mb-2">
                <span className={`px-2 py-0.5 rounded-full capitalize ${STATUS_STYLES[report.status]}`}>{report.status}</span>
                <span className="px-2 py-0.5 rounded-full bg-gray-100 text-gray-700">
                  {report.source === "quiz" ? "Quiz" : "AI practice test"}: {report.source_title}
                </span>
                <span className="text-gray-500">
                  {report.reporter_name} · {formatDateTime(report.reported_at || report.created_at)}
                </span>
              </div>
              <p className="font-medium text-gray-900 whitespace-pre-wrap">{report.question?.text}</p>
              {report.question?.options?.length > 0 && (
                <ul className="mt-2 text-sm text-gray-700 space-y-0.5">
                  {report.question.options.map((option, i) => {
                    const letter = String.fromCharCode(65 + i);
                    const marked = report.question.correct_index === i || report.question.correct_answer === letter;
                    return (
                      <li key={i} className={marked ? "font-semibold text-green-700" : ""}>
                        {letter}. {option}{marked ? " (marked correct)" : ""}
                      </li>
                    );
                  })}
                </ul>
              )}
              <p className="mt-3 text-sm">
                <span className="font-semibold text-gray-800">{REASON_LABELS[report.reason] || report.reason}</span>
                {report.comment && <span className="text-gray-700"> — “{report.comment}”</span>}
              </p>
              {report.status === "open" ? (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    placeholder="Note for the student (optional)"
                    aria-label="Note for the student"
                    maxLength={500}
                    value={notes[report.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [report.id]: e.target.value })}
                    className="flex-1 min-w-[12rem] rounded-lg border border-gray-300 px-2 py-1.5 text-sm"
                  />
                  <button type="button" disabled={busyId === report.id} onClick={() => review(report, "resolved")}
                    className="px-3 py-1.5 rounded-lg bg-green-600 text-white text-sm font-semibold hover:bg-green-700 disabled:opacity-60">
                    Mark fixed
                  </button>
                  <button type="button" disabled={busyId === report.id} onClick={() => review(report, "dismissed")}
                    className="px-3 py-1.5 rounded-lg border border-gray-300 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-60">
                    Dismiss
                  </button>
                </div>
              ) : (
                <div className="mt-3 flex flex-wrap items-center gap-3 text-sm text-gray-600">
                  {report.resolution_note && <span>Note: {report.resolution_note}</span>}
                  <button type="button" disabled={busyId === report.id} onClick={() => review(report, "open")}
                    className="font-medium text-red-700 hover:text-red-800">
                    Reopen
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default ReportedQuestions;
