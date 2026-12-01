import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { useCourses } from "../hooks/useCourses";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";

function Courses({ onNavigate }) {
  const navigate = useNavigate();
  const { role, hasRole } = useAuth();
  const { courses, loading, error, loadCourses } = useCourses();
  const [query, setQuery] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ title: "", code: "", description: "" });

  useEffect(() => {
    loadCourses();
  }, []);

  const createCourse = async (event) => {
    event.preventDefault();
    await apiService.createCourse(form);
    setForm({ title: "", code: "", description: "" });
    setShowCreate(false);
    await loadCourses();
  };

  const enroll = async (courseId) => {
    await apiService.enrollCourse(courseId);
    await loadCourses();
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
              <button onClick={() => setShowCreate(!showCreate)} className="px-4 py-2 bg-blue-600 text-white rounded-lg">
                Create Course
              </button>
            )}
          </div>

          {showCreate && (
            <form onSubmit={createCourse} className="bg-white p-5 rounded-xl shadow mb-6 grid md:grid-cols-4 gap-3">
              <input required placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="border rounded px-3 py-2" />
              <input required placeholder="Code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} className="border rounded px-3 py-2" />
              <input placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="border rounded px-3 py-2" />
              <button className="bg-green-600 text-white rounded px-3 py-2">Save</button>
            </form>
          )}

          <div className="flex gap-2 mb-6">
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search title or code" className="flex-1 border rounded-lg px-4 py-2" />
            <button onClick={() => loadCourses(query)} className="px-4 py-2 border rounded-lg bg-white">Search</button>
          </div>

          {error && <p className="text-red-600 mb-4">{error}</p>}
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
