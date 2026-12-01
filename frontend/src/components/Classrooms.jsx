import React, { useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ArrowRightIcon, Bars3Icon, PlusIcon, UserGroupIcon } from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";

function Classrooms({ onNavigate }) {
  const { user, hasRole, isDemo } = useAuth();
  const isAdmin = hasRole("admin");
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [classrooms, setClassrooms] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [formError, setFormError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [name, setName] = useState("");
  const [section, setSection] = useState("");
  const [subject, setSubject] = useState("");
  const [joinCode, setJoinCode] = useState("");

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const [classroomData, assignmentData] = await Promise.all([
        apiService.listClassrooms(),
        apiService.listAssignments(),
      ]);
      setClassrooms(classroomData.classrooms || []);
      setAssignments(assignmentData.assignments || []);
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isDemo) load();
  }, [isDemo, load]);

  if (isDemo) return <Navigate to="/dashboard" replace />;

  const createClassroom = async (event) => {
    event.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      await apiService.createClassroom({ name, section, subject });
      setName("");
      setSection("");
      setSubject("");
      setShowCreateForm(false);
      await load();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const joinClassroom = async (event) => {
    event.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      await apiService.joinClassroom(joinCode);
      setJoinCode("");
      await load();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSaving(false);
    }
  };

  const inputClass = "w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 outline-none";

  return (
    <div className="min-h-screen bg-gray-50">
      <Sidebar sidebarOpen={sidebarOpen} setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate} currentPage="classrooms" theme="white" />

      <main className={`transition-all duration-300 min-h-screen ${sidebarOpen ? "lg:ml-64" : "lg:ml-16"}`}>
        <div className="lg:hidden bg-white border-b border-gray-200 px-4 py-3 flex items-center justify-between">
          <button onClick={() => setSidebarOpen(true)} className="p-2 hover:bg-gray-100 rounded-lg" aria-label="Open menu">
            <Bars3Icon className="w-6 h-6" />
          </button>
          <h1 className="text-lg font-bold">Classrooms</h1>
          <div className="w-10" />
        </div>

        <div className="px-6 py-8 max-w-6xl mx-auto">
          <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-3xl font-bold text-gray-900 mb-2">Classrooms</h2>
              <p className="text-gray-600">
                Create a classroom as its teacher, or join with a code as a student. You can do both.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-3">
              <button type="button" onClick={() => setShowCreateForm((shown) => !shown)}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
                <PlusIcon className="w-5 h-5" /> Create as teacher
              </button>
              <form onSubmit={joinClassroom} className="flex flex-wrap gap-2">
                <label className="sr-only" htmlFor="classroom-join-code">Classroom join code</label>
                <input id="classroom-join-code" value={joinCode}
                  onChange={(event) => setJoinCode(event.target.value.toUpperCase())}
                  maxLength={6} minLength={6} required placeholder="6-character code"
                  className={`${inputClass} w-52 uppercase tracking-widest`} />
                <button type="submit" disabled={saving}
                  className="px-5 py-3 bg-white border border-gray-300 text-gray-800 rounded-xl font-semibold hover:bg-gray-100 disabled:opacity-50">
                  Join as student
                </button>
              </form>
            </div>
          </header>

          {showCreateForm && (
            <form onSubmit={createClassroom}
              className="mb-6 bg-white rounded-2xl border border-gray-200 p-6 grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="md:col-span-3">
                <h3 className="text-lg font-semibold text-gray-900">New classroom</h3>
              </div>
              <div>
                <label htmlFor="classroom-name" className="block text-sm font-medium text-gray-700 mb-2">Class name</label>
                <input id="classroom-name" value={name} onChange={(event) => setName(event.target.value)}
                  maxLength={120} required className={inputClass} placeholder="e.g. Biology 101" />
              </div>
              <div>
                <label htmlFor="classroom-section" className="block text-sm font-medium text-gray-700 mb-2">Section</label>
                <input id="classroom-section" value={section} onChange={(event) => setSection(event.target.value)}
                  maxLength={100} className={inputClass} placeholder="e.g. Section A" />
              </div>
              <div>
                <label htmlFor="classroom-subject" className="block text-sm font-medium text-gray-700 mb-2">Subject</label>
                <input id="classroom-subject" value={subject} onChange={(event) => setSubject(event.target.value)}
                  maxLength={100} className={inputClass} placeholder="e.g. Biology" />
              </div>
              <div className="md:col-span-3 flex gap-3">
                <button type="submit" disabled={saving}
                  className="px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700 disabled:opacity-50">
                  {saving ? "Creating..." : "Create"}
                </button>
                <button type="button" onClick={() => setShowCreateForm(false)}
                  className="px-5 py-3 bg-gray-100 text-gray-700 rounded-xl font-semibold hover:bg-gray-200">
                  Cancel
                </button>
              </div>
            </form>
          )}

          {formError && (
            <div role="alert" className="mb-6 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
              {formError}
            </div>
          )}

          {loading ? (
            <div className="flex justify-center py-20">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-red-600" />
            </div>
          ) : error ? (
            <div role="alert" className="p-4 bg-red-50 border border-red-200 rounded-xl text-red-700">
              Could not load classrooms: {error}
            </div>
          ) : classrooms.length === 0 ? (
            <div className="bg-white rounded-2xl border border-gray-200 p-10 text-center">
              <UserGroupIcon className="w-10 h-10 text-gray-400 mx-auto mb-3" />
              <p className="text-gray-700 font-medium">
                You have not created or joined a classroom yet.
              </p>
              <p className="text-sm text-gray-500 mt-1">Create one to teach, or join with your teacher's code.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
              {classrooms.map((classroom) => {
                const isOwner = isAdmin || classroom.teacher_id === user?.id;
                const assignmentCount = assignments.filter((assignment) =>
                  assignment.classroom_id === classroom.id
                ).length;
                return (
                  <article key={classroom.id} className="bg-white rounded-2xl border border-gray-200 overflow-hidden">
                    <div className="h-2 bg-gradient-to-r from-red-600 to-red-800" />
                    <div className="p-5">
                      <p className="text-xs font-semibold uppercase tracking-wide text-red-700">
                        {classroom.subject || "Classroom"}
                      </p>
                      <h3 className="mt-1 text-xl font-bold text-gray-900">{classroom.name}</h3>
                      {classroom.section && <p className="text-sm text-gray-600">{classroom.section}</p>}
                      <p className="mt-3 text-sm text-gray-600">
                        {isOwner
                          ? `You are the teacher · ${classroom.student_count} students`
                          : `You are a student · Teacher: ${classroom.teacher_name || "Teacher"}`}
                      </p>
                      {isOwner && (
                        <p className="mt-3 text-sm text-gray-600">
                          Join code <span className="font-bold tracking-widest text-gray-900">{classroom.join_code}</span>
                        </p>
                      )}
                      <button type="button"
                        onClick={() => navigate(`/assignments?classroom_id=${encodeURIComponent(classroom.id)}`)}
                        className="mt-5 w-full flex items-center justify-between rounded-xl bg-gray-50 px-4 py-3 text-sm font-semibold text-gray-800 hover:bg-red-50 hover:text-red-700">
                        <span>{assignmentCount} assignment{assignmentCount === 1 ? "" : "s"}</span>
                        <span className="inline-flex items-center gap-2">Open <ArrowRightIcon className="w-4 h-4" /></span>
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

export default Classrooms;
