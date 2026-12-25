import React, { useCallback, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Bars3Icon, FlagIcon, PlusIcon } from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";
import QuizEditor from "./quizzes/QuizEditor";
import QuizManage from "./quizzes/QuizManage";
import QuizTake from "./quizzes/QuizTake";
import AttemptResult from "./quizzes/AttemptResult";
import ReportedQuestions from "./quizzes/ReportedQuestions";
import { WINDOW_STYLES, formatDateTime } from "./quizzes/format";

// Teacher-authored timed course quizzes (MIM — FR-QZ-01..09).
// Teachers create, publish and review quizzes for their courses; enrolled students take them.
// `?course_id=` limits the list to one course.
function Quizzes({ onNavigate }) {
  const { hasRole, isDemo } = useAuth();
  const isTeacher = hasRole("teacher", "admin");
  const courseId = new URLSearchParams(useLocation().search).get("course_id") || "";
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [quizzes, setQuizzes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  // list | create | edit | manage | student | take | result
  const [view, setView] = useState({ mode: "list" });

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const data = await apiService.listQuizzes(courseId);
      setQuizzes(data.quizzes || []);
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [courseId]);

  useEffect(() => {
    if (!isDemo) load();
  }, [isDemo, load]);

  if (isDemo) return <Navigate to="/dashboard" replace />;

  const selected = quizzes.find((q) => q.id === view.quizId);
  const replaceQuiz = (saved) =>
    setQuizzes((current) =>
      current.some((q) => q.id === saved.id)
        ? current.map((q) => (q.id === saved.id ? saved : q))
        : [saved, ...current]
    );
  const backToList = () => {
    setView({ mode: "list" });
    load();
  };

  const startAttempt = async (quiz) => {
    try {
      setError(null);
      const attempt = await apiService.startQuizAttempt(quiz.id);
      setView({ mode: "take", quizId: quiz.id, attempt });
    } catch (err) {
      setError(err.message);
    }
  };

  const renderContent = () => {
    if (view.mode === "create") {
      return (
        <QuizEditor courseId={courseId} onCancel={() => setView({ mode: "list" })}
          onSaved={(saved) => {
            replaceQuiz(saved);
            setView({ mode: "manage", quizId: saved.id });
          }} />
      );
    }
    if (view.mode === "edit" && selected) {
      return (
        <QuizEditor quiz={selected} onCancel={() => setView({ mode: "manage", quizId: selected.id })}
          onSaved={(saved) => {
            replaceQuiz(saved);
            setView({ mode: "manage", quizId: saved.id });
          }} />
      );
    }
    if (view.mode === "manage" && selected) {
      return (
        <QuizManage key={selected.id + selected.updated_at} quiz={selected} onBack={backToList}
          onEdit={() => setView({ mode: "edit", quizId: selected.id })}
          onChanged={replaceQuiz}
          onDeleted={(id) => {
            setQuizzes((current) => current.filter((q) => q.id !== id));
            setView({ mode: "list" });
          }} />
      );
    }
    if (view.mode === "reports") {
      return <ReportedQuestions onBack={backToList} />;
    }
    if (view.mode === "take") {
      return (
        <QuizTake attempt={view.attempt}
          onFinished={(result) => setView({ mode: "result", quizId: view.quizId, attempt: result })} />
      );
    }
    if (view.mode === "result") {
      return (
        <div className="max-w-4xl">
          <button type="button" onClick={backToList} className="text-sm font-medium text-red-700 hover:text-red-800 mb-4">
            ← All quizzes
          </button>
          <AttemptResult attempt={view.attempt} quizEndAt={selected?.end_at} />
        </div>
      );
    }
    if (view.mode === "student" && selected) {
      return <StudentQuiz quiz={selected} onBack={backToList} onStart={() => startAttempt(selected)}
        onViewAttempt={(attempt) => setView({ mode: "result", quizId: selected.id, attempt })} />;
    }
    return renderList();
  };

  const renderList = () => (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-3xl font-bold text-gray-900 mb-2">Quizzes</h2>
          <p className="text-gray-600">
            {isTeacher
              ? "Timed MCQ quizzes for your courses"
              : "Timed quizzes from the courses you are enrolled in"}
          </p>
        </div>
        {isTeacher && (
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => setView({ mode: "reports" })}
              className="inline-flex items-center gap-2 px-5 py-3 border border-gray-300 bg-white text-gray-800 rounded-xl font-semibold hover:bg-gray-50">
              <FlagIcon className="w-5 h-5" /> Reported questions
            </button>
            <button type="button" data-tour="quizzes-new" onClick={() => setView({ mode: "create" })}
              className="inline-flex items-center gap-2 px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
              <PlusIcon className="w-5 h-5" /> New quiz
            </button>
          </div>
        )}
      </div>

      {error && (
        <div role="alert" className="mb-4 p-4 bg-red-50 border border-red-200 rounded-xl text-red-700">{error}</div>
      )}
      {loading ? (
        <div className="flex items-center justify-center py-20">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-red-600" aria-label="Loading"></div>
        </div>
      ) : quizzes.length === 0 ? (
        <p className="text-center text-gray-600 py-16">
          {isTeacher
            ? "No quizzes yet. Create one with “New quiz”."
            : "No quizzes yet. Quizzes appear here when a teacher of one of your courses publishes them."}
        </p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {quizzes.map((quiz) => {
            const status = WINDOW_STYLES[quiz.window_status];
            return (
              <button key={quiz.id} type="button"
                onClick={() => setView({ mode: isTeacher ? "manage" : "student", quizId: quiz.id })}
                className="text-left bg-white rounded-xl border border-gray-200 hover:border-red-300 hover:shadow-lg transition-all p-5 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-gray-900">{quiz.title}</h3>
                  <span className={`shrink-0 px-2 py-0.5 rounded-full text-xs font-semibold ${status.className}`}>
                    {status.label}
                  </span>
                </div>
                <p className="text-xs text-gray-500">{quiz.course_title}</p>
                <p className="text-sm text-gray-600">
                  {quiz.question_count} questions · {quiz.duration_minutes} min
                </p>
                {quiz.end_at && (
                  <p className="text-sm text-gray-700">
                    {quiz.window_status === "upcoming"
                      ? `Opens ${formatDateTime(quiz.start_at)}`
                      : quiz.window_status === "open"
                        ? `Closes ${formatDateTime(quiz.end_at)}`
                        : `Closed ${formatDateTime(quiz.end_at)}`}
                  </p>
                )}
                {isTeacher ? (
                  <p className="text-sm text-gray-700">
                    {quiz.attempt_count} attempt{quiz.attempt_count === 1 ? "" : "s"}
                    {quiz.average_percent != null && ` · avg ${quiz.average_percent}%`}
                  </p>
                ) : (
                  <p className="text-sm font-medium text-gray-800">
                    {quiz.in_progress_attempt_id
                      ? "In progress — continue"
                      : quiz.best_percent != null
                        ? `Best score ${quiz.best_percent}%`
                        : `${quiz.attempts_left} attempt${quiz.attempts_left === 1 ? "" : "s"} left`}
                  </p>
                )}
              </button>
            );
          })}
        </div>
      )}
    </>
  );

  return (
    <div className="min-h-screen bg-gray-50">
      <Sidebar sidebarOpen={sidebarOpen} setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate} currentPage="quizzes" theme="white" />
      <div className={`transition-all duration-300 min-h-screen ${sidebarOpen ? "lg:ml-64" : "lg:ml-16"}`}>
        <div className="lg:hidden bg-white border-b border-gray-200 px-4 py-3 flex items-center justify-between">
          <button onClick={() => setSidebarOpen(true)} className="p-2 hover:bg-gray-100 rounded-lg" aria-label="Open menu">
            <Bars3Icon className="w-6 h-6" />
          </button>
          <h1 className="text-lg font-bold">Quizzes</h1>
          <div className="w-10"></div>
        </div>
        <div className="px-6 py-8">{renderContent()}</div>
      </div>
    </div>
  );
}

// Student view of one quiz: rules, start/resume button and previous attempts.
function StudentQuiz({ quiz, onBack, onStart, onViewAttempt }) {
  const [attempts, setAttempts] = useState([]);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiService
      .listQuizAttempts(quiz.id)
      .then((data) => setAttempts((data.attempts || []).filter((a) => a.status === "submitted")))
      .catch((err) => setError(err.message));
  }, [quiz.id]);

  const open = async (attemptId) => {
    try {
      onViewAttempt(await apiService.getQuizAttempt(attemptId));
    } catch (err) {
      setError(err.message);
    }
  };

  const canStart = quiz.window_status === "open" && (quiz.in_progress_attempt_id || quiz.attempts_left > 0);
  return (
    <div className="max-w-3xl space-y-6">
      <button type="button" onClick={onBack} className="text-sm font-medium text-red-700 hover:text-red-800">
        ← All quizzes
      </button>
      <section className="bg-white rounded-xl border border-gray-200 p-6 space-y-3">
        <h2 className="text-3xl font-bold text-gray-900">{quiz.title}</h2>
        <p className="text-gray-600">{quiz.course_title}</p>
        {quiz.description && <p className="text-gray-700 whitespace-pre-wrap">{quiz.description}</p>}
        <ul className="text-sm text-gray-700 space-y-1">
          <li>{quiz.question_count} multiple-choice questions</li>
          <li>{quiz.duration_minutes} minute time limit — answers are submitted automatically when time runs out</li>
          <li>Open {formatDateTime(quiz.start_at)} – {formatDateTime(quiz.end_at)}</li>
          <li>Attempts: {quiz.attempts_used} used of {quiz.max_attempts}</li>
          {quiz.topics?.length > 0 && <li>Topics: {quiz.topics.join(", ")}</li>}
        </ul>
        {error && <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">{error}</div>}
        {canStart ? (
          <button type="button" onClick={onStart}
            className="px-6 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
            {quiz.in_progress_attempt_id ? "Continue quiz" : "Start quiz"}
          </button>
        ) : (
          <p className="text-sm font-medium text-gray-700">
            {quiz.window_status === "upcoming"
              ? `This quiz opens ${formatDateTime(quiz.start_at)}.`
              : quiz.window_status === "closed"
                ? "This quiz is closed."
                : "You have used all your attempts."}
          </p>
        )}
      </section>

      {attempts.length > 0 && (
        <section className="bg-white rounded-xl border border-gray-200 p-6">
          <h3 className="text-lg font-bold text-gray-900 mb-3">Your attempts</h3>
          <ul className="divide-y">
            {attempts.map((a) => (
              <li key={a.id} className="py-2 flex items-center justify-between">
                <span className="text-gray-800">
                  {a.correct}/{a.total} ({a.percent}%) · {formatDateTime(a.submitted_at)}
                </span>
                <button type="button" onClick={() => open(a.id)} className="text-sm font-medium text-red-700 hover:text-red-800">
                  View result
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default Quizzes;
