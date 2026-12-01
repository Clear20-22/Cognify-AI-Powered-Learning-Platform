import React, { useState } from "react";
import { useAuth } from "../hooks/useAuth.jsx";
import Sidebar from "./Sidebar";
import UnreadBadge from "./UnreadBadge";
import { useUnreadBadges } from "../hooks/useUnreadBadges.jsx";
import {
  ChatBubbleLeftRightIcon,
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
  PresentationChartBarIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";

// Defined outside Dashboard so cards keep their identity across re-renders
// (otherwise the entrance animation replays on every re-render).
const QuickActionCard = ({
  icon: Icon,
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
          Let's go
        </span>
        <ArrowRightIcon className="w-4 h-4 ml-2 transition-transform duration-300 group-hover:translate-x-2" />
      </div>
    </div>
  </button>
);

function Dashboard({ onNavigate }) {
  const { user, hasRole, isDemo } = useAuth();
  const { counts, unreadChatIds } = useUnreadBadges();
  // Floating chat button: opens the chat with unread replies if there is one.
  const openChat = () => {
    if (!onNavigate) return;
    const unreadId = unreadChatIds[unreadChatIds.length - 1];
    onNavigate(unreadId ? `chat/${encodeURIComponent(unreadId)}` : "chat");
  };
  const [sidebarOpen, setSidebarOpen] = useState(true);

  // Quick actions mirror the sidebar pages (except Dashboard, Profile, Sign out),
  // with the same role rules as Sidebar.jsx.
  const quickActions = [
    { id: "chat", icon: PlusIcon, title: "Start New Chat", description: "Begin a new learning conversation with AI", color: "from-red-500 to-red-600" },
    { id: "notes", icon: DocumentTextIcon, title: "Review Notes", description: "Access your saved study materials", color: "from-blue-500 to-blue-600" },
    { id: "documents", icon: BookOpenIcon, title: "Upload Documents", description: "Upload PDFs and presentations to study", color: "from-purple-500 to-purple-600" },
    { id: "practicetest", icon: AcademicCapIcon, title: "Take Practice Test", description: "Test your knowledge with AI-generated exams", color: "from-green-500 to-green-600" },
    { id: "performance", icon: TrophyIcon, title: "Track Performance", description: "View detailed analytics and progress", color: "from-yellow-500 to-orange-600" },
    { id: "history", icon: ClockIcon, title: "View History", description: "Review your past chats and exam results", color: "from-gray-500 to-gray-700" },
  ];
  if (!isDemo) {
    quickActions.push({ id: "classrooms", icon: BuildingLibraryIcon, title: "Classrooms", description: "Join classes, see assignments and live quizzes", color: "from-teal-500 to-teal-600" });
  }
  if (!isDemo && hasRole("teacher", "admin")) {
    quickActions.push({ id: "teacher", icon: PresentationChartBarIcon, title: "Teacher Dashboard", description: "Track submissions and student progress", color: "from-indigo-500 to-indigo-600" });
  }
  if (hasRole("admin")) {
    quickActions.push({ id: "admin", icon: ShieldCheckIcon, title: "Admin", description: "Manage users, roles and account status", color: "from-pink-500 to-rose-600" });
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
              Welcome back,{" "}
              {user?.name?.split(" ")[0] ||
                user?.email?.split("@")[0] ||
                "Student"}
              ! 👋
            </h1>
            <p className="text-gray-600 text-lg">
              Here's what's happening with your learning today
            </p>
          </div>

          {/* Quick Actions */}
          <div className="mb-8">
            <div className="mb-6">
              <h2 className="text-2xl font-bold text-gray-800">
                Where to next? ✨
              </h2>
              <p className="text-gray-500 mt-1">
                Pick up where you left off, or explore something new.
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
                  onClick={() => onNavigate && onNavigate(action.id)}
                />
              ))}
            </div>
          </div>
        </div>
      </main>

      {/* Floating chat button (bottom right) */}
      <button
        type="button"
        onClick={openChat}
        aria-label={counts.chat ? `Open chat (${counts.chat} unread)` : "Open chat"}
        className="group fixed bottom-6 right-6 sm:bottom-8 sm:right-8 z-50 w-14 h-14 rounded-full bg-gradient-to-br from-red-500 to-red-700 text-white shadow-lg shadow-red-600/40 flex items-center justify-center transition-all duration-300 hover:scale-110 hover:shadow-xl hover:shadow-red-600/50 focus:outline-none focus-visible:ring-4 focus-visible:ring-red-300"
      >
        {/* Soft pulsing halo */}
        <span className="absolute inset-0 rounded-full bg-red-500 opacity-40 animate-ping motion-reduce:hidden" />
        <ChatBubbleLeftRightIcon className="relative w-7 h-7 transition-transform duration-300 group-hover:-rotate-12" />
        <UnreadBadge count={counts.chat} className="absolute -top-1 -right-1" />
        {/* Hover label that slides out to the left of the button */}
        <span
          role="tooltip"
          className="pointer-events-none absolute right-full mr-3 top-1/2 -translate-y-1/2 whitespace-nowrap rounded-full bg-gray-900 px-4 py-2 text-sm font-medium text-white shadow-lg opacity-0 translate-x-2 transition-all duration-300 group-hover:opacity-100 group-hover:translate-x-0 group-focus-visible:opacity-100 group-focus-visible:translate-x-0"
        >
          {counts.chat ? "You have a new reply 💬" : "Got a question? Ask me ✨"}
        </span>
      </button>
    </div>
  );
}

export default Dashboard;
