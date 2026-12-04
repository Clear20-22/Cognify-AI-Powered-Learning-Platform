import { useCallback, useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";

function CourseDetail({ onNavigate }) {
  const { courseId } = useParams();
  const navigate = useNavigate();
  const { user, role } = useAuth();
  const [course, setCourse] = useState(null);
  const [students, setStudents] = useState([]);
  const [file, setFile] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setError("");
      const courseData = await apiService.getCourse(courseId);
      setCourse(courseData);
      const canManage = role === "admin" || (role === "teacher" && user?.id === courseData.owner_id);
      if (canManage) {
        setStudents(await apiService.getCourseStudents(courseId));
      } else {
        setStudents([]);
      }
    } catch (err) {
      setError(err.message || "Unable to load course.");
    }
  }, [courseId, role, user?.id]);

  useEffect(() => { void load(); }, [load]);

  const unenroll = async () => {
    setError("");
    setBusy(true);
    try {
      await apiService.unenrollCourse(courseId);
      await load();
    } catch (err) {
      setError(err.message || "Unable to unenroll from course.");
    } finally {
      setBusy(false);
    }
  };

  const upload = async (event) => {
    event.preventDefault();
    if (!file) {
      setError("Select a PDF or PPTX file to upload.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      await apiService.uploadCourseMaterial(courseId, file);
      setFile(null);
      await load();
    } catch (err) {
      setError(err.message || "Unable to upload material.");
    } finally {
      setBusy(false);
    }
  };

  const removeStudent = async (studentId) => {
    setError("");
    setBusy(true);
    try {
      await apiService.removeCourseStudent(courseId, studentId);
      await load();
    } catch (err) {
      setError(err.message || "Unable to remove student.");
    } finally {
      setBusy(false);
    }
  };

  const download = async (material) => {
    setError("");
    try {
      await apiService.downloadCourseMaterial(courseId, material.id, material.filename);
    } catch (err) {
      setError(err.message || "Unable to download material.");
    }
  };

  if (!course) return <div className="p-10">{error || "Loading course..."}</div>;
  const canManage = role === "admin" || (role === "teacher" && user?.id === course.owner_id);
  const canViewMaterials = course.is_enrolled || canManage;

  return (
    <div className="min-h-screen bg-gray-50 flex">
      <Sidebar isOpen={true} onNavigate={onNavigate} />
      <main className="flex-1 p-6 md:p-10">
        <button onClick={() => navigate("/courses")} className="text-blue-700 mb-4">&larr; All courses</button>
        <div className="max-w-5xl mx-auto">
          {error && <p className="text-red-600 mb-4">{error}</p>}
          <section className="bg-white rounded-xl shadow p-6">
            <p className="text-sm font-bold text-blue-700">{course.code}</p>
            <h1 className="text-3xl font-bold mt-2">{course.title}</h1>
            <p className="text-gray-600 mt-3">{course.description}</p>
            {role === "student" && course.is_enrolled && (
              <button disabled={busy} onClick={unenroll} className="mt-4 px-4 py-2 border border-red-500 text-red-600 rounded-lg">Un-enroll</button>
            )}
          </section>

          {canViewMaterials ? (
            <section className="bg-white rounded-xl shadow p-6 mt-6">
              <h2 className="text-xl font-bold mb-4">Lecture Materials</h2>
              {canManage && (
                <form onSubmit={upload} className="flex gap-3 mb-4">
                  <input type="file" accept=".pdf,.pptx" onChange={(e) => setFile(e.target.files?.[0] || null)} />
                  <button disabled={busy} className="px-4 py-2 bg-blue-600 text-white rounded-lg">Upload</button>
                </form>
              )}
              {(course.materials || []).length === 0 ? <p className="text-gray-500">No materials yet.</p> :
                course.materials.map((material) => (
                  <div key={material.id} className="border-b py-3">
                    <span className="font-medium">{material.filename}</span>
                    <span className="text-sm text-gray-500 ml-3">{material.file_type.toUpperCase()} · {Math.ceil(material.size / 1024)} KB</span>
                    <button onClick={() => download(material)} className="ml-4 text-blue-700 underline">Download</button>
                  </div>
                ))}
            </section>
          ) : role === "student" ? (
            <p className="mt-6 text-gray-600">Enroll to access course materials.</p>
          ) : null}

          {canManage && (
            <section className="bg-white rounded-xl shadow p-6 mt-6">
              <h2 className="text-xl font-bold mb-4">Enrolled Students</h2>
              {students.length === 0 ? <p className="text-gray-500">No students enrolled.</p> :
                students.map((student) => (
                  <div key={student.id} className="flex items-center justify-between border-b py-3">
                    <div><p className="font-medium">{student.full_name || "Student"}</p><p className="text-sm text-gray-500">{student.email}</p></div>
                    <button disabled={busy} onClick={() => removeStudent(student.id)} className="text-red-600">Remove</button>
                  </div>
                ))}
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

export default CourseDetail;
