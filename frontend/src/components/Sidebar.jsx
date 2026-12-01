import React from "react";
import {
  SparklesIcon,
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  BookOpenIcon,
  ChartBarIcon,
  AcademicCapIcon,
  TrophyIcon,
  ClockIcon,
  XMarkIcon,
  BuildingLibraryIcon,
} from "@heroicons/react/24/outline";
import { UserCircleIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
import { PresentationChartBarIcon } from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";

function Sidebar({
  sidebarOpen,
  setSidebarOpen,
  onNavigate,
  currentPage = "dashboard",
  theme = "white",
}) {
  const navItems = [
    { id: "dashboard", icon: ChartBarIcon, label: "Dashboard" },
    { id: "chat", icon: ChatBubbleLeftRightIcon, label: "Chat" },
    { id: "notes", icon: DocumentTextIcon, label: "Notes" },
    { id: "documents", icon: BookOpenIcon, label: "Documents" },
    { id: "practicetest", icon: AcademicCapIcon, label: "Practice Tests" },
    { id: "performance", icon: TrophyIcon, label: "Performance" },
    { id: "history", icon: ClockIcon, label: "History" },
  ];

  // Account pages, shown by role (FR-AUTH-07). Demo sessions have no account.
  const { hasRole, isDemo } = useAuth();
  if (!isDemo) {
    navItems.push({ id: "classrooms", icon: BuildingLibraryIcon, label: "Classrooms" });
    navItems.push({ id: "profile", icon: UserCircleIcon, label: "Profile" });
  }
  if (hasRole("admin")) {
    navItems.push({ id: "admin", icon: ShieldCheckIcon, label: "Admin" });
  }
  // Teacher dashboard (FR-TDSH-01)
  if (!isDemo && hasRole("teacher", "admin")) {
    navItems.push({ id: "teacher", icon: PresentationChartBarIcon, label: "Teacher Dashboard" });
  }

  // Theme configurations
  const themes = {
    white: {
      bg: "bg-white",
      logo: "bg-gradient-to-br from-red-600 to-red-800",
      logoIcon: "text-white",
      logoText: "text-red-800",
      activeButton: "bg-red-50 text-red-600",
      inactiveButton: "hover:bg-gray-100 text-gray-700",
      toggleButton: "hover:bg-gray-100 text-gray-700",
      closeButton: "hover:bg-gray-100 text-gray-600",
    },
    red: {
      bg: "bg-gradient-to-b from-red-900 via-red-800 to-red-900",
      logo: "bg-white",
      logoIcon: "text-red-600",
      logoText: "text-white",
      activeButton: "bg-red-700 text-white",
      inactiveButton: "hover:bg-red-700 text-red-100",
      toggleButton: "hover:bg-red-700 text-red-100",
      closeButton: "hover:bg-red-700 text-white",
    },
  };

  const currentTheme = themes[theme] || themes.white;

  return (
    <>
      {/* Mobile Sidebar Overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed top-0 left-0 h-full ${
          currentTheme.bg
        } shadow-xl z-50 transform transition-all duration-300 lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        } ${sidebarOpen ? "w-64" : "lg:w-16"}`}
      >
        <div className={sidebarOpen ? "p-6" : "p-1"}>
          {/* Logo Section */}
          <div className="mb-8 flex items-center justify-between">
            <div
              className={`flex items-center ${
                sidebarOpen ? "space-x-3" : ""
              }`}
            >
              <div
                className={`${sidebarOpen ? "w-10 h-10" : "w-7 h-7"} flex-shrink-0 ${currentTheme.logo} rounded-xl flex items-center justify-center`}
              >
                <SparklesIcon className={`${sidebarOpen ? "w-6 h-6" : "w-4 h-4"} ${currentTheme.logoIcon}`} />
              </div>
              {sidebarOpen && (
                <span className={`text-xl font-bold ${currentTheme.logoText}`}>
                  Cognify AI
                </span>
              )}
            </div>
            {sidebarOpen && (
              <button
                onClick={() => setSidebarOpen(false)}
                className={`lg:hidden p-2 ${currentTheme.closeButton} rounded-lg flex-shrink-0`}
                aria-label="Close sidebar"
              >
                <XMarkIcon className="w-5 h-5" />
              </button>
            )}
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className={`hidden lg:flex items-center justify-center p-1.5 ${currentTheme.toggleButton} rounded-lg flex-shrink-0`}
              title={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
              aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                <rect x="3.5" y="5" width="17" height="14" rx="1.5" strokeWidth="1.8" />
                <path d="M9 5v14" strokeWidth="1.8" />
              </svg>
            </button>
          </div>

          {/* Navigation Items */}
          <nav className="space-y-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = currentPage === item.id;

              return (
                <button
                  key={item.id}
                  onClick={() => onNavigate && onNavigate(item.id)}
                  className={`w-full flex items-center rounded-xl font-medium transition-colors ${
                    sidebarOpen ? "px-4 py-3 space-x-3" : "p-3 justify-center"
                  } ${
                    isActive
                      ? currentTheme.activeButton
                      : currentTheme.inactiveButton
                  }`}
                  title={item.label}
                >
                  <Icon className="w-5 h-5 flex-shrink-0" />
                  {sidebarOpen && <span>{item.label}</span>}
                </button>
              );
            })}
          </nav>

        </div>
      </aside>
    </>
  );
}

export default Sidebar;
