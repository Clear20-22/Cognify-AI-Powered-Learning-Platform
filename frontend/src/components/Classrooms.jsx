import React, { useCallback, useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { ArrowRightIcon, Bars3Icon, PlusIcon, UserGroupIcon } from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";
import { useUnreadBadges } from "../hooks/useUnreadBadges.jsx";
import UnreadBadge from "./UnreadBadge";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";

function Classrooms({ onNavigate }) {
  const { user, hasRole, isDemo } = useAuth();
  const isAdmin = hasRole("admin");
  const navigate = useNavigate();
  const { classroomId } = useParams();
  const { unseenByClassroom, markAnnouncementsSeen, refreshAnnouncements } = useUnreadBadges();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [classrooms, setClassrooms] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [announcements, setAnnouncements] = useState([]);
  const [classroomPeople, setClassroomPeople] = useState({ teachers: [], students: [] });
  const [classroomTab, setClassroomTab] = useState("stream");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [formError, setFormError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [name, setName] = useState("");
  const [section, setSection] = useState("");
  const [subject, setSubject] = useState("");
  const [joinCode, setJoinCode] = useState("");
  const [announcementTitle, setAnnouncementTitle] = useState("");
  const [announcementContent, setAnnouncementContent] = useState("");
  const [showAnnouncementForm, setShowAnnouncementForm] = useState(false);
  const [savingAnnouncement, setSavingAnnouncement] = useState(false);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const [classroomData, assignmentData, announcementData, peopleData] = await Promise.all([
        apiService.listClassrooms(),
        apiService.listAssignments(),
        classroomId
          ? apiService.listClassroomAnnouncements(classroomId)
          : Promise.resolve({ announcements: [] }),
        classroomId
          ? apiService.listClassroomPeople(classroomId)
          : Promise.resolve({ teachers: [], students: [] }),
      ]);
      setClassrooms(classroomData.classrooms || []);
      setAssignments(assignmentData.assignments || []);
      setAnnouncements(announcementData.announcements || []);
      setClassroomPeople(peopleData);
      setError(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [classroomId]);

  useEffect(() => {
    if (!isDemo) load();
  }, [isDemo, load]);

  // Opening a classroom marks its announcements as seen (clears the sidebar badge);
  // the classroom list refreshes the badge counts.
  useEffect(() => {
    if (loading || isDemo) return;
    if (classroomId) markAnnouncementsSeen(announcements.map((announcement) => announcement.id));
    else refreshAnnouncements();
  }, [loading, isDemo, classroomId, announcements, markAnnouncementsSeen, refreshAnnouncements]);

  useEffect(() => {
    setClassroomTab("stream");
    setShowAnnouncementForm(false);
    setFormError(null);
  }, [classroomId]);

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

  const createAnnouncement = async (event) => {
    event.preventDefault();
    setSavingAnnouncement(true);
    setFormError(null);
    try {
      const announcement = await apiService.createClassroomAnnouncement(classroomId, {
        title: announcementTitle,
        content: announcementContent,
      });
      setAnnouncements((current) => [announcement, ...current]);
      setAnnouncementTitle("");
      setAnnouncementContent("");
      setShowAnnouncementForm(false);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSavingAnnouncement(false);
    }
  };

  const selectedClassroom = classrooms.find((classroom) => classroom.id === classroomId);
  const classroomAssignments = assignments.filter(
    (assignment) => assignment.classroom_id === classroomId
  );
  const isClassroomTeacher = Boolean(
    selectedClassroom && (isAdmin || selectedClassroom.teacher_id === user?.id)
  );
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
          <h1 className="text-lg font-bold">{classroomId ? selectedClassroom?.name || "Classroom" : "Classrooms"}</h1>
          <div className="w-10" />
        </div>

        <div className="px-6 py-8 max-w-6xl mx-auto">
          <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-3xl font-bold text-gray-900 mb-2">
                {classroomId ? selectedClassroom?.name || "Classroom" : "Classrooms"}
              </h2>
              <p className="text-gray-600">
                {classroomId
                  ? "Class announcements and assignments"
                  : "Create a classroom as its teacher, or join with a code as a student. You can do both."}
              </p>
            </div>
            {!classroomId && <div data-tour="classrooms-actions" className="flex flex-col sm:flex-row gap-3">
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
            </div>}
          </header>

          {!classroomId && showCreateForm && (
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

          {!classroomId && formError && (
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
              Could not load {classroomId ? "classroom" : "classrooms"}: {error}
            </div>
          ) : classroomId && selectedClassroom ? (
            <div className="space-y-6">
              <button type="button" onClick={() => navigate("/classrooms")}
                className="text-sm font-medium text-red-700 hover:text-red-800">
                ← Back to classrooms
              </button>

              <header className="bg-white rounded-2xl border border-gray-200 p-6 flex flex-wrap items-start justify-between gap-5">
                <div>
                  <p className="text-sm font-semibold uppercase tracking-wide text-red-700">
                    {selectedClassroom.subject || "Classroom"}
                    {selectedClassroom.section && ` · ${selectedClassroom.section}`}
                  </p>
                  <h2 className="mt-2 text-3xl font-bold text-gray-900">{selectedClassroom.name}</h2>
                  <p className="mt-2 text-sm text-gray-600">
                    {isClassroomTeacher
                      ? `You are the teacher · ${selectedClassroom.student_count} students`
                      : `Teacher: ${selectedClassroom.teacher_name || "Teacher"}`}
                  </p>
                </div>
                {isClassroomTeacher && (
                  <p className="rounded-xl bg-red-50 px-4 py-3 text-sm text-red-800">
                    Join code <span className="ml-1 font-bold tracking-widest">{selectedClassroom.join_code}</span>
                  </p>
                )}
              </header>

              <nav className="flex justify-center border-b border-gray-200 bg-white" role="tablist"
                aria-label="Classroom sections">
                {[
                  { id: "stream", label: "Stream" },
                  { id: "classwork", label: "Classwork" },
                  { id: "people", label: "People" },
                ].map((tab) => (
                  <button key={tab.id} type="button" role="tab"
                    id={`classroom-tab-${tab.id}`}
                    aria-selected={classroomTab === tab.id}
                    aria-controls={`classroom-panel-${tab.id}`}
                    onClick={() => setClassroomTab(tab.id)}
                    className={`min-w-28 border-b-4 px-6 py-4 text-sm font-semibold transition-colors ${
                      classroomTab === tab.id
                        ? "border-blue-600 text-blue-700"
                        : "border-transparent text-gray-600 hover:bg-gray-50 hover:text-gray-900"
                    }`}>
                    {tab.label}
                  </button>
                ))}
              </nav>

              {classroomTab === "stream" && (
                <section id="classroom-panel-stream" role="tabpanel"
                  aria-labelledby="classroom-tab-stream"
                  className="mx-auto max-w-4xl bg-white rounded-2xl border border-gray-200">
                  <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-5 border-b border-gray-100">
                    <div>
                      <h3 className="text-xl font-bold text-gray-900">Announcements</h3>
                      <p className="mt-1 text-sm text-gray-500">Updates shared with everyone in this classroom.</p>
                    </div>
                    {isClassroomTeacher && (
                      <button type="button" onClick={() => setShowAnnouncementForm((shown) => !shown)}
                        className="inline-flex items-center gap-2 px-4 py-2.5 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
                        <PlusIcon className="w-5 h-5" /> New announcement
                      </button>
                    )}
                  </div>

                  {showAnnouncementForm && isClassroomTeacher && (
                    <form onSubmit={createAnnouncement} className="p-6 border-b border-gray-100 space-y-4">
                      <div>
                        <label htmlFor="announcement-title" className="block text-sm font-medium text-gray-700 mb-2">
                          Title
                        </label>
                        <input id="announcement-title" value={announcementTitle}
                          onChange={(event) => setAnnouncementTitle(event.target.value)}
                          maxLength={150} required className={inputClass} placeholder="Announcement title" />
                      </div>
                      <div>
                        <label htmlFor="announcement-content" className="block text-sm font-medium text-gray-700 mb-2">
                          Message
                        </label>
                        <textarea id="announcement-content" value={announcementContent}
                          onChange={(event) => setAnnouncementContent(event.target.value)}
                          maxLength={5000} rows={4} required className={`${inputClass} resize-y`}
                          placeholder="Share an update with your classroom" />
                      </div>
                      <div className="flex gap-3">
                        <button type="submit" disabled={savingAnnouncement}
                          className="px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700 disabled:opacity-50">
                          {savingAnnouncement ? "Posting..." : "Post announcement"}
                        </button>
                        <button type="button" onClick={() => setShowAnnouncementForm(false)}
                          className="px-5 py-3 bg-gray-100 text-gray-700 rounded-xl font-semibold hover:bg-gray-200">
                          Cancel
                        </button>
                      </div>
                    </form>
                  )}

                  {formError && (
                    <div role="alert" className="m-6 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-700">
                      {formError}
                    </div>
                  )}

                  {announcements.length === 0 ? (
                    <p className="px-6 py-12 text-center text-gray-500">
                      No announcements yet.
                      {isClassroomTeacher && " Post one to share an update with your students."}
                    </p>
                  ) : (
                    <div className="divide-y divide-gray-100">
                      {announcements.map((announcement) => (
                        <article key={announcement.id} className="px-6 py-5">
                          <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <h4 className="font-semibold text-gray-900">{announcement.title}</h4>
                            <time className="text-xs text-gray-500" dateTime={announcement.created_at}>
                              {new Date(announcement.created_at).toLocaleString()}
                            </time>
                          </div>
                          <p className="mt-1 text-xs text-gray-500">Posted by {announcement.teacher_name || "Teacher"}</p>
                          <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-gray-700">{announcement.content}</p>
                        </article>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {classroomTab === "classwork" && (
                <section id="classroom-panel-classwork" role="tabpanel"
                  aria-labelledby="classroom-tab-classwork"
                  className="mx-auto max-w-5xl">
                  <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-xl font-bold text-gray-900">Classwork</h3>
                      <p className="mt-1 text-sm text-gray-500">
                        {classroomAssignments.length} assignment{classroomAssignments.length === 1 ? "" : "s"}
                      </p>
                    </div>
                    {isClassroomTeacher && (
                      <button type="button"
                        onClick={() => navigate(`/assignments?classroom_id=${encodeURIComponent(classroomId)}`, {
                          state: { openCreate: true },
                        })}
                        className="inline-flex items-center gap-2 px-4 py-2.5 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700">
                        <PlusIcon className="w-5 h-5" /> Create assignment
                      </button>
                    )}
                  </div>

                  {classroomAssignments.length === 0 ? (
                    <div className="rounded-2xl border border-gray-200 bg-white px-6 py-12 text-center text-gray-500">
                      {isClassroomTeacher
                        ? "No classwork yet. Create an assignment to share it with your students."
                        : "No classwork has been posted yet."}
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {classroomAssignments.map((assignment) => (
                        <button key={assignment.id} type="button"
                          onClick={() => navigate(`/assignments?classroom_id=${encodeURIComponent(classroomId)}`, {
                            state: { openId: assignment.id },
                          })}
                          className="w-full rounded-2xl border border-gray-200 bg-white p-5 text-left hover:border-blue-300 hover:shadow-sm">
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div>
                              <h4 className="font-semibold text-gray-900">{assignment.title}</h4>
                              <p className="mt-1 text-sm text-gray-500">
                                Due {new Date(assignment.deadline).toLocaleString()}
                              </p>
                            </div>
                            {!isClassroomTeacher && assignment.my_status && (
                              <span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold capitalize text-blue-700">
                                {assignment.my_status}
                              </span>
                            )}
                          </div>
                          {assignment.description && (
                            <p className="mt-3 line-clamp-2 text-sm text-gray-600">{assignment.description}</p>
                          )}
                          {!isClassroomTeacher && assignment.my_status === "graded" && (
                            <p className="mt-3 text-sm font-semibold text-green-700">
                              {assignment.my_marks} / {assignment.max_marks} marks
                            </p>
                          )}
                        </button>
                      ))}
                    </div>
                  )}
                </section>
              )}

              {classroomTab === "people" && (
                <section id="classroom-panel-people" role="tabpanel"
                  aria-labelledby="classroom-tab-people"
                  className="mx-auto max-w-4xl space-y-8">
                  <div className="rounded-2xl border border-gray-200 bg-white">
                    <div className="border-b border-gray-200 px-6 py-5">
                      <h3 className="text-xl font-semibold text-gray-900">Teachers</h3>
                    </div>
                    {classroomPeople.teachers.length === 0 ? (
                      <p className="px-6 py-5 text-sm text-gray-500">Teacher information is unavailable.</p>
                    ) : classroomPeople.teachers.map((teacher) => (
                      <div key={teacher.id} className="flex items-center gap-4 border-b border-gray-100 px-6 py-4 last:border-b-0">
                        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-blue-50 text-sm font-semibold text-blue-700">
                          {teacher.full_name.charAt(0).toUpperCase()}
                        </span>
                        <span className="text-sm font-medium text-gray-800">{teacher.full_name}</span>
                      </div>
                    ))}
                  </div>

                  <div className="rounded-2xl border border-gray-200 bg-white">
                    <div className="border-b border-gray-200 px-6 py-5">
                      <h3 className="text-xl font-semibold text-gray-900">Classmates</h3>
                    </div>
                    {classroomPeople.students.filter((student) => student.id !== user?.id).length === 0 ? (
                      <p className="px-6 py-5 text-sm text-gray-500">No classmates have joined yet.</p>
                    ) : classroomPeople.students
                      .filter((student) => student.id !== user?.id)
                      .map((student) => (
                        <div key={student.id} className="flex items-center gap-4 border-b border-gray-100 px-6 py-4 last:border-b-0">
                          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-gray-100 text-sm font-semibold text-gray-700">
                            {student.full_name.charAt(0).toUpperCase()}
                          </span>
                          <span className="text-sm font-medium text-gray-800">{student.full_name}</span>
                        </div>
                      ))}
                  </div>
                </section>
              )}
            </div>
          ) : classroomId ? (
            <div role="alert" className="p-4 bg-red-50 border border-red-200 rounded-xl text-red-700">
              Classroom not found or you do not have access.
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
                const unseenCount = unseenByClassroom[classroom.id] || 0;
                return (
                  <article key={classroom.id} className="relative bg-white rounded-2xl border border-gray-200 overflow-hidden">
                    {unseenCount > 0 && (
                      <span className="absolute top-4 right-4 inline-flex items-center gap-1.5 text-xs font-semibold text-red-700">
                        New <UnreadBadge count={unseenCount} />
                      </span>
                    )}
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
                        onClick={() => navigate(`/classrooms/${encodeURIComponent(classroom.id)}`)}
                        className="mt-5 w-full flex items-center justify-between rounded-xl bg-gray-50 px-4 py-3 text-sm font-semibold text-gray-800 hover:bg-red-50 hover:text-red-700">
                        <span>{assignmentCount} assignment{assignmentCount === 1 ? "" : "s"}</span>
                        <span className="inline-flex items-center gap-2">Open classroom <ArrowRightIcon className="w-4 h-4" /></span>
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
