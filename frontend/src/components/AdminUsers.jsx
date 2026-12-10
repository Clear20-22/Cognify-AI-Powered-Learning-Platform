import React, { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { apiService } from "../services/apiService";
import Sidebar from "./Sidebar";
import { Bars3Icon } from "@heroicons/react/24/outline";

const ROLE_OPTIONS = [
  { value: "student", label: "Student" },
  { value: "teacher", label: "Teacher" },
  { value: "admin", label: "Admin" },
];

const toSummary = (user) => ({
  id: user.id,
  email: user.email,
  full_name: user.full_name,
  role: user.role,
  is_active: user.is_active,
  created_at: user.created_at,
  teacher_request: user.teacher_request || null,
  department: user.department || "",
});

// Admin user management (FR-AUTH-09). The backend enforces admin-only access;
// this page is also hidden from the sidebar and redirects non-admins.
function AdminUsers({ onNavigate }) {
  const { user, hasRole } = useAuth();
  const isAdmin = hasRole("admin");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [departments, setDepartments] = useState([]);
  const [institutionReport, setInstitutionReport] = useState(null);
  const [departmentName, setDepartmentName] = useState("");

  useEffect(() => {
    if (!isAdmin) return;
    const loadUsers = async () => {
      try {
        setLoading(true);
        const [data, departmentData, report] = await Promise.all([
          apiService.listUsers(),
          apiService.listInstitutionDepartments(),
          apiService.getInstitutionReport(),
        ]);
        setUsers(data.users || []);
        setDepartments(departmentData.departments || []);
        setInstitutionReport(report);
        setError(null);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };
    loadUsers();
  }, [isAdmin]);

  if (!isAdmin) {
    return <Navigate to="/dashboard" replace />;
  }

  const replaceUser = (updated) =>
    setUsers((current) =>
      current.map((u) => (u.id === updated.id ? toSummary(updated) : u))
    );

  const changeRole = async (target, role) => {
    if (role === target.role) return;
    setBusyId(target.id);
    setNotice(null);
    try {
      replaceUser(await apiService.setUserRole(target.id, role));
      setNotice({
        type: "success",
        text: `${target.email} is now ${ROLE_OPTIONS.find((r) => r.value === role).label}`,
      });
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  // Teacher sign-ups without an invite code wait here for approval (A4)
  const decideTeacher = async (target, approve) => {
    setBusyId(target.id);
    setNotice(null);
    try {
      replaceUser(await apiService.decideTeacherRequest(target.id, approve));
      setNotice({
        type: "success",
        text: approve
          ? `${target.email} is now a Teacher`
          : `Teacher request from ${target.email} declined`,
      });
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const toggleActive = async (target) => {
    const activate = !target.is_active;
    if (
      !activate &&
      !window.confirm(
        `Deactivate ${target.email}? They will not be able to sign in until reactivated.`
      )
    ) {
      return;
    }
    setBusyId(target.id);
    setNotice(null);
    try {
      replaceUser(await apiService.setUserStatus(target.id, activate));
      setNotice({
        type: "success",
        text: `${target.email} ${activate ? "reactivated" : "deactivated"}`,
      });
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const addDepartment = async (e) => {
    e.preventDefault();
    const name = departmentName.trim();
    if (!name) return;
    try {
      await apiService.addInstitutionDepartment(name);
      setDepartments((current) =>
        [...new Set([...current, name])].sort((a, b) => a.localeCompare(b))
      );
      setDepartmentName("");
      setNotice({ type: "success", text: `Department ${name} added` });
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    }
  };

  const removeDepartment = async (name) => {
    if (!window.confirm(`Remove department ${name}?`)) return;
    try {
      await apiService.removeInstitutionDepartment(name);
      setDepartments((current) => current.filter((item) => item !== name));
      setUsers((current) =>
        current.map((item) =>
          item.department === name ? { ...item, department: "" } : item
        )
      );
      setNotice({ type: "success", text: `Department ${name} removed` });
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    }
  };

  const changeDepartment = async (target, department) => {
    setBusyId(target.id);
    try {
      await apiService.assignUserDepartment(target.id, department);
      setUsers((current) =>
        current.map((item) =>
          item.id === target.id ? { ...item, department } : item
        )
      );
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    } finally {
      setBusyId(null);
    }
  };

  const importStudents = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setLoading(true);
      const result = await apiService.importInstitutionStudents(file);
      const students = result.students || [];
      if (students.length) {
        // No email service yet (A1): download the one-time passwords to hand to students.
        const quote = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
        const lines = ["email,department,temporary_password"].concat(
          students.map((s) => [s.email, s.department, s.temporary_password].map(quote).join(","))
        );
        const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = "imported-students-passwords.csv";
        link.click();
        URL.revokeObjectURL(url);
      }
      const skipped = result.skipped ? `; ${result.skipped} skipped (500-row limit)` : "";
      setNotice({
        type: "success",
        text: `Imported ${result.imported} student(s); ${result.failed} failed${skipped}.${
          students.length ? " One-time passwords were downloaded — share them privately; students should change them in Profile." : ""
        }`,
      });
      const data = await apiService.listUsers();
      setUsers(data.users || []);
      setDepartments((await apiService.listInstitutionDepartments()).departments || []);
      setInstitutionReport(await apiService.getInstitutionReport());
    } catch (err) {
      setNotice({ type: "error", text: err.message });
    } finally {
      setLoading(false);
      e.target.value = "";
    }
  };

  const query = search.trim().toLowerCase();
  const filteredUsers = users.filter((u) => {
    if (roleFilter && u.role !== roleFilter) return false;
    if (statusFilter === "active" && !u.is_active) return false;
    if (statusFilter === "inactive" && u.is_active) return false;
    if (statusFilter === "pending" && u.teacher_request !== "pending") return false;
    if (!query) return true;
    return [u.full_name, u.email].some((text) =>
      (text || "").toLowerCase().includes(query)
    );
  });

  const counts = {
    total: users.length,
    student: users.filter((u) => u.role === "student").length,
    teacher: users.filter((u) => u.role === "teacher").length,
    admin: users.filter((u) => u.role === "admin").length,
    inactive: users.filter((u) => !u.is_active).length,
    pending: users.filter((u) => u.teacher_request === "pending").length,
  };

  const formatDate = (value) =>
    value
      ? new Date(value).toLocaleDateString("en-US", {
          month: "short",
          day: "numeric",
          year: "numeric",
        })
      : "—";

  const selectClass =
    "px-4 py-3 border border-gray-200 rounded-xl bg-white focus:outline-none focus:ring-2 focus:ring-red-500 focus:border-transparent";

  return (
    <div className="min-h-screen bg-gray-50">
      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate}
        currentPage="admin"
        theme="white"
      />

      <div
        className={`transition-all duration-300 min-h-screen ${
          sidebarOpen ? "lg:ml-64" : "lg:ml-16"
        }`}
      >
        {/* Mobile Header */}
        <div className="lg:hidden bg-white border-b border-gray-200 px-4 py-3 flex items-center justify-between">
          <button
            onClick={() => setSidebarOpen(true)}
            className="p-2 hover:bg-gray-100 rounded-lg"
            aria-label="Open menu"
          >
            <Bars3Icon className="w-6 h-6" />
          </button>
          <h1 className="text-lg font-bold">Admin</h1>
          <div className="w-10"></div>
        </div>

        <div className="px-6 py-8">
          <div className="mb-8">
            <h2 className="text-3xl font-bold text-gray-900 mb-2">
              User Management
            </h2>
            <p className="text-gray-600">
              View all accounts, change roles, and deactivate or reactivate users
            </p>
          </div>

          {/* Summary */}
          <div className="grid grid-cols-2 sm:grid-cols-6 gap-4 mb-6">
            {[
              { label: "Total users", value: counts.total },
              { label: "Students", value: counts.student },
              { label: "Teachers", value: counts.teacher },
              { label: "Admins", value: counts.admin },
              { label: "Deactivated", value: counts.inactive },
              { label: "Teacher requests", value: counts.pending },
            ].map((stat) => (
              <div
                key={stat.label}
                className="bg-white rounded-xl border border-gray-200 p-4"
              >
                <p className="text-2xl font-bold text-gray-900">{stat.value}</p>
                <p className="text-xs text-gray-500">{stat.label}</p>
              </div>
            ))}
          </div>

          <div className="grid lg:grid-cols-2 gap-4 mb-6">
            <section className="bg-white rounded-2xl border border-gray-200 p-5">
              <h3 className="font-semibold text-gray-900 mb-3">Departments</h3>
              <form onSubmit={addDepartment} className="flex gap-2 mb-3">
                <input
                  value={departmentName}
                  onChange={(e) => setDepartmentName(e.target.value)}
                  placeholder="Department name"
                  className="flex-1 px-3 py-2 border border-gray-200 rounded-lg"
                />
                <button type="submit" className="px-4 py-2 bg-red-600 text-white rounded-lg font-semibold">
                  Add
                </button>
              </form>
              <div className="flex flex-wrap gap-2">
                {departments.length === 0 ? (
                  <p className="text-sm text-gray-500">No departments configured.</p>
                ) : departments.map((department) => (
                  <span key={department} className="inline-flex items-center gap-2 px-3 py-1.5 bg-gray-100 rounded-full text-sm">
                    {department}
                    <button
                      type="button"
                      onClick={() => removeDepartment(department)}
                      className="text-red-600 hover:text-red-800"
                      aria-label={`Remove ${department}`}
                    >
                      x
                    </button>
                  </span>
                ))}
              </div>
            </section>

            <section className="bg-white rounded-2xl border border-gray-200 p-5">
              <h3 className="font-semibold text-gray-900 mb-3">Bulk student import</h3>
              <p className="text-sm text-gray-600 mb-3">
                CSV columns: <code>email,name,department</code> (up to 500 rows).
              </p>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={importStudents}
                aria-label="Import students CSV"
                className="block w-full text-sm text-gray-600"
              />
              {institutionReport && (
                <p className="mt-3 text-sm text-gray-700">
                  Institution: {institutionReport.totals.students} students, {institutionReport.totals.teachers} teachers, {institutionReport.totals.departments} departments
                </p>
              )}
            </section>
          </div>

          {/* Filters */}
          <div className="flex flex-col sm:flex-row gap-3 mb-4">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by name or email..."
              aria-label="Search users"
              className="flex-1 px-4 py-3 border border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-red-500 focus:border-transparent"
            />
            <select
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
              aria-label="Filter by role"
              className={selectClass}
            >
              <option value="">All roles</option>
              {ROLE_OPTIONS.map((r) => (
                <option key={r.value} value={r.value}>
                  {r.label}
                </option>
              ))}
            </select>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by status"
              className={selectClass}
            >
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Deactivated</option>
              <option value="pending">Teacher request pending</option>
            </select>
          </div>

          {notice && (
            <div
              role={notice.type === "success" ? "status" : "alert"}
              className={`mb-4 p-3 border rounded-xl text-sm font-medium ${
                notice.type === "success"
                  ? "bg-green-50 border-green-200 text-green-700"
                  : "bg-red-50 border-red-200 text-red-700"
              }`}
            >
              {notice.text}
            </div>
          )}

          {/* Users table */}
          {loading ? (
            <div className="flex items-center justify-center py-20">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-red-600"></div>
            </div>
          ) : error ? (
            <div
              role="alert"
              className="p-4 bg-red-50 border border-red-200 rounded-xl text-red-700"
            >
              Could not load users: {error}
            </div>
          ) : filteredUsers.length === 0 ? (
            <p className="text-center text-gray-600 py-16">
              No users match these filters.
            </p>
          ) : (
            <div className="bg-white rounded-2xl border border-gray-200 overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-gray-50 text-left text-gray-600">
                  <tr>
                    <th className="px-4 py-3 font-semibold">User</th>
                    <th className="px-4 py-3 font-semibold">Role</th>
                    <th className="px-4 py-3 font-semibold">Department</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold">Joined</th>
                    <th className="px-4 py-3 font-semibold text-right">
                      Action
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {filteredUsers.map((u) => {
                    const isSelf = u.id === user?.id;
                    const busy = busyId === u.id;
                    return (
                      <tr key={u.id} className={u.is_active ? "" : "bg-gray-50"}>
                        <td className="px-4 py-3">
                          <p className="font-medium text-gray-900">
                            {u.full_name || "—"}
                            {isSelf && (
                              <span className="ml-2 text-xs text-gray-500">
                                (you)
                              </span>
                            )}
                          </p>
                          <p className="text-gray-500 break-all">{u.email}</p>
                        </td>
                        <td className="px-4 py-3">
                          <select
                            value={u.role}
                            onChange={(e) => changeRole(u, e.target.value)}
                            disabled={isSelf || busy}
                            aria-label={`Role for ${u.email}`}
                            title={isSelf ? "You cannot change your own role" : ""}
                            className="px-3 py-2 border border-gray-200 rounded-lg bg-white disabled:opacity-60 disabled:cursor-not-allowed"
                          >
                            {ROLE_OPTIONS.map((r) => (
                              <option key={r.value} value={r.value}>
                                {r.label}
                              </option>
                            ))}
                          </select>
                          {u.teacher_request === "pending" && (
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              <span className="px-2 py-1 rounded-full text-xs font-semibold bg-yellow-100 text-yellow-800">
                                Wants to be a teacher
                              </span>
                              <button
                                onClick={() => decideTeacher(u, true)}
                                disabled={busy}
                                className="px-2 py-1 rounded-lg text-xs font-semibold text-green-700 hover:bg-green-50 disabled:opacity-50"
                              >
                                Approve
                              </button>
                              <button
                                onClick={() => decideTeacher(u, false)}
                                disabled={busy}
                                className="px-2 py-1 rounded-lg text-xs font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
                              >
                                Decline
                              </button>
                            </div>
                          )}
                          {u.teacher_request === "declined" && (
                            <p className="mt-1 text-xs text-gray-500">Teacher request declined</p>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <select
                            value={u.department || ""}
                            onChange={(e) => changeDepartment(u, e.target.value)}
                            disabled={busy}
                            aria-label={`Department for ${u.email}`}
                            className="px-3 py-2 border border-gray-200 rounded-lg bg-white disabled:opacity-60"
                          >
                            <option value="">No department</option>
                            {departments.map((department) => (
                              <option key={department} value={department}>
                                {department}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className={`px-2 py-1 rounded-full text-xs font-semibold ${
                              u.is_active
                                ? "bg-green-100 text-green-700"
                                : "bg-gray-200 text-gray-600"
                            }`}
                          >
                            {u.is_active ? "Active" : "Deactivated"}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-gray-600 whitespace-nowrap">
                          {formatDate(u.created_at)}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <button
                            onClick={() => toggleActive(u)}
                            disabled={isSelf || busy}
                            title={
                              isSelf ? "You cannot deactivate your own account" : ""
                            }
                            className={`px-3 py-2 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
                              u.is_active
                                ? "text-red-600 hover:bg-red-50"
                                : "text-green-700 hover:bg-green-50"
                            }`}
                          >
                            {busy
                              ? "Saving..."
                              : u.is_active
                              ? "Deactivate"
                              : "Reactivate"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default AdminUsers;
