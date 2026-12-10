import React, { useState } from "react";
import { useAuth } from "../hooks/useAuth.jsx";
import Sidebar from "./Sidebar";
import { useTranslation } from "react-i18next";
import TourPrompt from "./TourPrompt";
import {
  SparklesIcon,
  DocumentTextIcon,
  AcademicCapIcon,
  ClockIcon,
  BookOpenIcon,
  TrophyIcon,
  ArrowRightIcon,
  Bars3Icon,
  PlusIcon,
  BuildingLibraryIcon,
  RectangleStackIcon,
  PresentationChartBarIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";

// Defined outside Dashboard so cards keep their identity across re-renders
// (otherwise the entrance animation replays on every re-render).
const QuickActionCard = ({
  icon: Icon,
  ctaLabel,
  title,
  description,
  color,
  onClick,
  index = 0,
}) => (
  <button
    onClick={onClick}
    style={{ animationDelay: `${index * 80}ms` }}
    className="feature-card-enter group relative overflow-hidden bg-white rounded-3xl p-8 min-h-[230px] text-left border border-gray-100 shadow-lg transition-all duration-500 ease-out hover:-translate-y-2 hover:shadow-2xl hover:border-transparent focus:outline-none focus-visible:ring-4 focus-visible:ring-red-200"
  >
    {/* Gradient tint that washes in on hover */}
    <div
      className={`absolute inset-0 bg-gradient-to-br ${color} opacity-0 group-hover:opacity-[0.07] transition-opacity duration-500`}
    />
    {/* Decorative glowing orb in the corner */}
    <div
      className={`absolute -top-12 -right-12 w-40 h-40 rounded-full bg-gradient-to-br ${color} opacity-10 blur-2xl transition-all duration-700 group-hover:opacity-30 group-hover:scale-150`}
    />
    {/* Accent bar that grows across the top */}
    <div
      className={`absolute top-0 left-0 h-1.5 w-0 bg-gradient-to-r ${color} transition-all duration-500 group-hover:w-full`}
    />

    <div className="relative flex h-full flex-col">
      <div className="relative mb-6 w-16 h-16">
        {/* Soft pulse ring behind the icon */}
        <span
          className={`absolute inset-0 rounded-2xl bg-gradient-to-br ${color} opacity-0 group-hover:opacity-40 group-hover:animate-ping`}
        />
        <div
          className={`relative w-16 h-16 bg-gradient-to-br ${color} rounded-2xl flex items-center justify-center shadow-lg transition-transform duration-500 group-hover:scale-110 group-hover:-rotate-6`}
        >
          <Icon className="w-8 h-8 text-white" />
        </div>
      </div>
      <h3 className="text-xl font-bold text-gray-800 mb-2 transition-colors group-hover:text-gray-900">
        {title}
      </h3>
      <p className="text-gray-600 text-sm leading-relaxed mb-6">
        {description}
      </p>
      <div className="mt-auto flex items-center text-red-600 font-semibold text-sm">
        <span className="transition-all duration-300 group-hover:tracking-wide">
          {ctaLabel}
        </span>
        <ArrowRightIcon className="w-4 h-4 ml-2 transition-transform duration-300 group-hover:translate-x-2" />
      </div>
    </div>
  </button>
);

function Dashboard({ onNavigate }) {
  const { user, hasRole, isDemo } = useAuth();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const { t } = useTranslation();

  // Quick actions mirror the sidebar pages (except Dashboard, Profile, Sign out),
  // with the same role rules as Sidebar.jsx.
  const quickActions = [
    { id: "chat", icon: PlusIcon, title: t("dashboard.actions.chat.title"), description: t("dashboard.actions.chat.description"), color: "from-red-500 to-red-600" },
    { id: "notes", icon: DocumentTextIcon, title: t("dashboard.actions.notes.title"), description: t("dashboard.actions.notes.description"), color: "from-blue-500 to-blue-600" },
    { id: "documents", icon: BookOpenIcon, title: t("dashboard.actions.documents.title"), description: t("dashboard.actions.documents.description"), color: "from-purple-500 to-purple-600" },
    { id: "practicetest", icon: AcademicCapIcon, title: t("dashboard.actions.practicetest.title"), description: t("dashboard.actions.practicetest.description"), color: "from-green-500 to-green-600" },
    { id: "performance", icon: TrophyIcon, title: t("dashboard.actions.performance.title"), description: t("dashboard.actions.performance.description"), color: "from-yellow-500 to-orange-600" },
    { id: "history", icon: ClockIcon, title: t("dashboard.actions.history.title"), description: t("dashboard.actions.history.description"), color: "from-gray-500 to-gray-700" },
  ];
  if (!isDemo) {
    quickActions.push({ id: "classrooms", icon: BuildingLibraryIcon, title: t("dashboard.actions.classrooms.title"), description: t("dashboard.actions.classrooms.description"), color: "from-teal-500 to-teal-600" });
    quickActions.push({ id: "courses", icon: RectangleStackIcon, title: t("dashboard.actions.courses.title"), description: t("dashboard.actions.courses.description"), color: "from-red-500 to-rose-600" });
  }
  if (!isDemo && hasRole("teacher", "admin")) {
    quickActions.push({ id: "teacher", icon: PresentationChartBarIcon, title: t("dashboard.actions.teacher.title"), description: t("dashboard.actions.teacher.description"), color: "from-indigo-500 to-indigo-600" });
  }
  if (hasRole("admin")) {
    quickActions.push({ id: "admin", icon: ShieldCheckIcon, title: t("dashboard.actions.admin.title"), description: t("dashboard.actions.admin.description"), color: "from-pink-500 to-rose-600" });
  }

  return (
    <div className="min-h-screen bg-gradient-to-br from-red-50 via-white to-gray-50">
      {/* Navigation */}
      <nav className="bg-white/80 backdrop-blur-md shadow-sm sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex justify-between items-center">
            {/* Left - Logo & Mobile Menu */}
            <div className="flex items-center space-x-4">
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className="lg:hidden p-2 hover:bg-gray-100 rounded-lg transition-colors"
                aria-label={t("dashboard.openMenu")}
              >
                <Bars3Icon className="w-6 h-6 text-gray-700" />
              </button>

              {sidebarOpen && (
                <div className="flex items-center space-x-3">
                  <div className="w-10 h-10 bg-gradient-to-br from-red-600 to-red-800 rounded-xl flex items-center justify-center shadow-lg">
                    <SparklesIcon className="w-6 h-6 text-white" />
                  </div>
                  <h1 className="text-2xl font-bold bg-gradient-to-r from-red-600 to-red-800 bg-clip-text text-transparent">
                    Cognify AI
                  </h1>
                </div>
              )}
            </div>

          </div>
        </div>
      </nav>

      {/* Sidebar */}
      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate}
        currentPage="dashboard"
      />

      {/* Announces the start tour (M4); demo sessions skip it */}
      {!isDemo && <TourPrompt />}

      {/* Main Content */}
      <main
        className={`transition-all duration-300 p-6 lg:p-8 ${
          sidebarOpen ? "lg:ml-64" : "lg:ml-16"
        }`}
      >
        <div className="max-w-7xl mx-auto">
          {/* Welcome Header */}
          <div className="mb-8">
            <h1 className="text-4xl font-bold text-gray-800 mb-2">
              {t("dashboard.welcome", {
                name:
                  user?.name?.split(" ")[0] ||
                  user?.email?.split("@")[0] ||
                  t("common.student"),
              })}
            </h1>
            <p className="text-gray-600 text-lg">
              {t("dashboard.subtitle")}
            </p>
          </div>

          {/* Quick Actions */}
          <div className="mb-8">
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-800">
                {t("dashboard.whereNext")}
              </h2>
              <p className="text-gray-500 mt-1">
                {t("dashboard.whereNextHint")}
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {quickActions.map((action, index) => (
                <QuickActionCard
                  key={action.id}
                  index={index}
                  icon={action.icon}
                  title={action.title}
                  description={action.description}
                  color={action.color}
                  ctaLabel={t("dashboard.letsGo")}
                  onClick={() => onNavigate && onNavigate(action.id)}
                />
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}

export default Dashboard;
