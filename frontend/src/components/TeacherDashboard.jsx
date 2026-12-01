import React, { useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";
import { STATUS_STYLES, formatDateTime, timeLeft } from "./assignments/format";
import {
  Bars3Icon,
  ArrowPathIcon,
  PlusIcon,
  SignalIcon,
} from "@heroicons/react/24/outline";

const percent = (value) => (value === null || value === undefined ? "—" : `${value}%`);

function StatCard({ label, value, hint, highlight }) {
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <p className="text-sm text-gray-600">{label}</p>
      <p className={`mt-1 text-3xl font-bold ${highlight ? "text-red-600" : "text-gray-900"}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-gray-500">{hint}</p>}
    </div>
  );
}

function Section({ title, children, action }) {
  return (
    <section className="bg-white rounded-xl border border-gray-200">
      <div className="flex items-center justify-between gap-2 px-5 py-4 border-b border-gray-100">
        <h3 className="font-semibold text-gray-900">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

// Teacher Dashboard (FR-TDSH-01..03): a teacher's own assignments, students and
// submissions in one place. Admins see every assignment.
function TeacherDashboard({ onNavigate }) {
  const { hasRole, isDemo } = useAuth();
  const navigate = useNavigate();
  const allowed = !isDemo && hasRole("teacher", "admin");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setData(await apiService.getTeacherDashboard());
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (allowed) load();
  }, [allowed, load]);

  if (!allowed) {
    return <Navigate to="/dashboard" replace />;
  }

  const openAssignment = (id) => navigate("/assignments", { state: { openId: id } });

  const renderContent = () => {
    if (loading && !data) {
      return (
        <div className="flex items-center justify-center py-20">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-red-600"></div>
        </div>
      );
    }
    if (error && !data) {
      return (
        <div role="alert" className="p-4 bg-red-50 border border-red-200 rounded-xl text-red-700">
          Could not load the dashboard: {error}
        </div>
      );
    }

    const { totals, assignments, students, recent_submissions: recent } = data;
    const toReview = assignments.filter((a) => a.awaiting_review > 0)
      .sort((a, b) => b.awaiting_review - a.awaiting_review);
    const upcoming = assignments.filter((a) => !a.is_past_deadline);

    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard label="Assignments" value={totals.assignments}
            hint={`${totals.open_assignments} open`} />
          <StatCard label="Awaiting review" value={totals.awaiting_review}
            hint={`${totals.graded} graded`} highlight={totals.awaiting_review > 0} />
          <StatCard label="Students" value={totals.students}
            hint={`${totals.submissions} submissions · ${totals.late_submissions} late`} />
          <StatCard label="Average score" value={percent(totals.average_percent)}
            hint="Across graded work" />
        </div>

        {totals.assignments === 0 ? (
          <div className="bg-white rounded-xl border border-gray-200 p-10 text-center space-y-4">
            <p className="text-gray-600">You have no assignments yet.</p>
            <button type="button" onClick={() => onNavigate("assignments")}
              className="inline-flex items-center gap-2 px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
              <PlusIcon className="w-5 h-5" /> Create an assignment
            </button>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              <Section title="Needs review">
                {toReview.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-gray-600">All submissions are graded.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {toReview.map((a) => (
                      <li key={a.id}>
                        <button type="button" onClick={() => openAssignment(a.id)}
                          className="w-full flex items-center justify-between gap-3 px-5 py-3 text-left hover:bg-gray-50">
                          <span className="min-w-0">
                            <span className="block font-medium text-gray-900 truncate">{a.title}</span>
                            <span className="block text-xs text-gray-500">Due {formatDateTime(a.deadline)}</span>
                          </span>
                          <span className="shrink-0 px-2.5 py-1 rounded-full bg-red-50 text-red-700 text-sm font-semibold">
                            {a.awaiting_review} to review
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>

              <Section title="Upcoming deadlines">
                {upcoming.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-gray-600">No open assignments.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {upcoming.map((a) => (
                      <li key={a.id}>
                        <button type="button" onClick={() => openAssignment(a.id)}
                          className="w-full flex items-center justify-between gap-3 px-5 py-3 text-left hover:bg-gray-50">
                          <span className="min-w-0">
                            <span className="block font-medium text-gray-900 truncate">{a.title}</span>
                            <span className="block text-xs text-gray-500">{timeLeft(a.deadline)}</span>
                          </span>
                          <span className="shrink-0 text-sm text-gray-700">{a.submission_count} submitted</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </div>

            <Section title="Assignment results">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-gray-500 bg-gray-50">
                    <tr>
                      <th className="px-5 py-2 font-medium">Assignment</th>
                      <th className="px-3 py-2 font-medium">Deadline</th>
                      <th className="px-3 py-2 font-medium text-right">Submitted</th>
                      <th className="px-3 py-2 font-medium text-right">Graded</th>
                      <th className="px-3 py-2 font-medium text-right">Late</th>
                      <th className="px-5 py-2 font-medium text-right">Average</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {assignments.map((a) => (
                      <tr key={a.id} onClick={() => openAssignment(a.id)} className="cursor-pointer hover:bg-gray-50">
                        <td className="px-5 py-3">
                          <span className="font-medium text-gray-900">{a.title}</span>
                          {a.course_id && <span className="block text-xs text-gray-500">{a.course_id}</span>}
                        </td>
                        <td className={`px-3 py-3 whitespace-nowrap ${a.is_past_deadline ? "text-gray-500" : "text-gray-700"}`}>
                          {formatDateTime(a.deadline)}
                        </td>
                        <td className="px-3 py-3 text-right">{a.submission_count}</td>
                        <td className="px-3 py-3 text-right">{a.graded_count}</td>
                        <td className="px-3 py-3 text-right">{a.late_count}</td>
                        <td className="px-5 py-3 text-right whitespace-nowrap">
                          {a.average_marks === null ? "—" : `${a.average_marks} / ${a.max_marks} (${a.average_percent}%)`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>

            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
              <Section title="Students">
                {students.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-gray-600">No submissions yet.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead className="text-left text-gray-500 bg-gray-50">
                        <tr>
                          <th className="px-5 py-2 font-medium">Student</th>
                          <th className="px-3 py-2 font-medium text-right">Submitted</th>
                          <th className="px-3 py-2 font-medium text-right">Late</th>
                          <th className="px-5 py-2 font-medium text-right">Average</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100">
                        {students.map((s) => (
                          <tr key={s.student_id}>
                            <td className="px-5 py-3">
                              <span className="font-medium text-gray-900">{s.student_name || s.student_email}</span>
                              {s.student_name && <span className="block text-xs text-gray-500">{s.student_email}</span>}
                            </td>
                            <td className="px-3 py-3 text-right">{s.submitted}</td>
                            <td className="px-3 py-3 text-right">{s.late}</td>
                            <td className="px-5 py-3 text-right">{percent(s.average_percent)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Section>

              <Section title="Recent submissions">
                {recent.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-gray-600">No submissions yet.</p>
                ) : (
                  <ul className="divide-y divide-gray-100">
                    {recent.map((r) => (
                      <li key={r.submission_id}>
                        <button type="button" onClick={() => openAssignment(r.assignment_id)}
                          className="w-full flex items-center justify-between gap-3 px-5 py-3 text-left hover:bg-gray-50">
                          <span className="min-w-0">
                            <span className="block font-medium text-gray-900 truncate">
                              {r.student_name || r.student_email}
                            </span>
                            <span className="block text-xs text-gray-500 truncate">
                              {r.assignment_title} · {formatDateTime(r.submitted_at)}
                              {r.is_late && <span className="text-red-600"> · late</span>}
                            </span>
                          </span>
                          <span className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-semibold ${STATUS_STYLES[r.status].className}`}>
                            {r.status === "graded" ? `${r.marks} / ${r.max_marks}` : STATUS_STYLES[r.status].label}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </div>
          </>
        )}

        <Section title="Live quiz">
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <p className="text-sm text-gray-600">Run a live quiz with your class and see the leaderboard in real time.</p>
            <button type="button" onClick={() => navigate("/live/host")}
              className="inline-flex items-center gap-2 px-4 py-2 border border-gray-200 rounded-xl text-sm font-medium text-gray-700 hover:bg-gray-50">
              <SignalIcon className="w-4 h-4" /> Host a live quiz
            </button>
          </div>
        </Section>

        <p className="text-xs text-gray-500">
          Courses and teacher quizzes will appear here once those modules are added.
        </p>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-gray-50">
      <Sidebar sidebarOpen={sidebarOpen} setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate} currentPage="teacher" theme="white" />

      <div className={`transition-all duration-300 min-h-screen ${sidebarOpen ? "lg:ml-64" : "lg:ml-16"}`}>
        {/* Mobile Header */}
        <div className="lg:hidden bg-white border-b border-gray-200 px-4 py-3 flex items-center justify-between">
          <button onClick={() => setSidebarOpen(true)} className="p-2 hover:bg-gray-100 rounded-lg" aria-label="Open menu">
            <Bars3Icon className="w-6 h-6" />
          </button>
          <h1 className="text-lg font-bold">Teacher Dashboard</h1>
          <div className="w-10"></div>
        </div>

        <div className="px-6 py-8">
          <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-3xl font-bold text-gray-900 mb-2">Teacher Dashboard</h2>
              <p className="text-gray-600">
                {hasRole("admin") ? "All assignments and submissions" : "Your assignments, students and submissions"}
              </p>
            </div>
            <button type="button" onClick={load} disabled={loading}
              className="inline-flex items-center gap-2 px-4 py-2 bg-white border border-gray-200 rounded-xl text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50">
              <ArrowPathIcon className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /> Refresh
            </button>
          </div>
          {error && data && (
            <div role="alert" className="mb-4 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
              Could not refresh: {error}
            </div>
          )}
          {renderContent()}
        </div>
      </div>
    </div>
  );
}

export default TeacherDashboard;
