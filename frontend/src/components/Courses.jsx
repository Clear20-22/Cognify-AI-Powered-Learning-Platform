import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { useCourses } from "../hooks/useCourses";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";

function Courses({ onNavigate }) {
  const navigate = useNavigate();
  const { user, role, hasRole } = useAuth();
  const { courses, loading, error, loadCourses } = useCourses();
  const [query, setQuery] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ title: "", code: "", description: "" });
  const [editingCourseId, setEditingCourseId] = useState(null);
  const [mutationError, setMutationError] = useState("");

  useEffect(() => {
    void loadCourses();
  }, [loadCourses]);

  const saveCourse = async (event) => {
    event.preventDefault();
    setMutationError("");
    try {
      if (editingCourseId) {
        await apiService.updateCourse(editingCourseId, form);
      } else {
        await apiService.createCourse(form);
      }
    } catch (err) {
      setMutationError(err.message || "Unable to save course.");
      return;
    }
    setForm({ title: "", code: "", description: "" });
    setEditingCourseId(null);
    setShowCreate(false);
    await loadCourses(query);
  };

  const editCourse = (course) => {
    setMutationError("");
    setEditingCourseId(course.id);
    setForm({ title: course.title, code: course.code, description: course.description || "" });
    setShowCreate(true);
  };

  const deleteCourse = async (courseId) => {
    if (!window.confirm("Delete this course and its lecture materials?")) return;
    setMutationError("");
    try {
      await apiService.deleteCourse(courseId);
      await loadCourses(query);
    } catch (err) {
      setMutationError(err.message || "Unable to delete course.");
    }
  };

  const enroll = async (courseId) => {
    setMutationError("");
    try {
      await apiService.enrollCourse(courseId);
      await loadCourses(query);
    } catch (err) {
      setMutationError(err.message || "Unable to enroll in course.");
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex">
      <Sidebar isOpen={true} onNavigate={onNavigate} />
      <main className="flex-1 p-6 md:p-10">
        <div className="max-w-6xl mx-auto">
          <div className="flex items-center justify-between mb-6">
            <div>
              <p className="text-sm text-gray-500">FR-CRS-04 / FR-CRS-07</p>
              <h1 className="text-3xl font-bold">Courses</h1>
            </div>
            {hasRole("teacher", "admin") && (
              <button
                onClick={() => {
                  setMutationError("");
                  setEditingCourseId(null);
                  setForm({ title: "", code: "", description: "" });
                  setShowCreate(!showCreate);
                }}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg"
              >
                {showCreate ? "Cancel" : "Create Course"}
              </button>
            )}
          </div>

          {showCreate && (
            <form onSubmit={saveCourse} className="bg-white p-5 rounded-xl shadow mb-6 grid md:grid-cols-4 gap-3">
              <input required placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="border rounded px-3 py-2" />
              <input required placeholder="Code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} className="border rounded px-3 py-2" />
              <input placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="border rounded px-3 py-2" />
              <button className="bg-green-600 text-white rounded px-3 py-2">{editingCourseId ? "Update" : "Save"}</button>
              {editingCourseId && (
                <button
                  type="button"
                  onClick={() => {
                    setEditingCourseId(null);
                    setShowCreate(false);
                    setForm({ title: "", code: "", description: "" });
                  }}
                  className="border rounded px-3 py-2"
                >
                  Cancel
                </button>
              )}
            </form>
          )}

          <div className="flex gap-2 mb-6">
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search title or code" className="flex-1 border rounded-lg px-4 py-2" />
            <button onClick={() => loadCourses(query)} className="px-4 py-2 border rounded-lg bg-white">Search</button>
          </div>

          {error && <p className="text-red-600 mb-4">{error}</p>}
          {mutationError && <p role="alert" className="text-red-600 mb-4">{mutationError}</p>}
          {loading && <p>Loading courses...</p>}
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
            {courses.map((course) => (
              <article key={course.id} className="bg-white rounded-xl shadow p-5">
                <div className="flex justify-between">
                  <span className="text-xs font-bold text-blue-700">{course.code}</span>
                  <span className="text-xs text-gray-500">{course.student_count} students</span>
                </div>
                <h2 className="text-xl font-semibold mt-2">{course.title}</h2>
                <p className="text-sm text-gray-600 mt-2 line-clamp-3">{course.description}</p>
                <div className="mt-4 flex gap-2">
                  <button onClick={() => navigate(`/courses/${course.id}`)} className="px-3 py-2 border rounded-lg">View</button>
                  {role === "student" && !course.is_enrolled && (
                    <button onClick={() => enroll(course.id)} className="px-3 py-2 bg-green-600 text-white rounded-lg">Enroll</button>
                  )}
                  {course.is_enrolled && <span className="px-3 py-2 text-green-700">Enrolled</span>}
                  {(role === "admin" || (role === "teacher" && user?.id === course.owner_id)) && (
                    <>
                      <button onClick={() => editCourse(course)} className="px-3 py-2 border rounded-lg">Edit</button>
                      <button onClick={() => deleteCourse(course.id)} className="px-3 py-2 text-red-600 border border-red-300 rounded-lg">Delete</button>
                    </>
                  )}
                </div>
              </article>
            ))}
          </div>
        </div>
      </main>
    </div>
  );
}

export default Courses;
