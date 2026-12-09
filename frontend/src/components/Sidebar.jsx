import React, { useState } from "react";
import {
  ChatBubbleLeftRightIcon,
  DocumentTextIcon,
  BookOpenIcon,
  ChartBarIcon,
  AcademicCapIcon,
  TrophyIcon,
  ClockIcon,
  XMarkIcon,
  BuildingLibraryIcon,
  UserCircleIcon,
  ShieldCheckIcon,
  PresentationChartBarIcon,
  ArrowRightStartOnRectangleIcon,
  ClipboardDocumentCheckIcon,
  RectangleStackIcon,
} from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";
import Avatar from "./Avatar";
import { useUnreadBadges } from "../hooks/useUnreadBadges.jsx";
import UnreadBadge from "./UnreadBadge";

// GitHub-style account sidebar:
//   identity (avatar + name) -> Profile -> app pages -> role pages -> Sign out
function Sidebar({
  sidebarOpen: sidebarOpenProp,
  setSidebarOpen: setSidebarOpenProp,
  onNavigate,
  currentPage = "dashboard",
  theme = "white",
}) {
  const { user, hasRole, isDemo, signOut } = useAuth();
  // Pages that do not pass sidebarOpen/setSidebarOpen (e.g. Courses) get a
  // self-managed sidebar plus a spacer so their content is not hidden under it.
  const isControlled = typeof setSidebarOpenProp === "function";
  const [ownOpen, setOwnOpen] = useState(true);
  const sidebarOpen = isControlled ? sidebarOpenProp : ownOpen;
  const setSidebarOpen = isControlled ? setSidebarOpenProp : setOwnOpen;
  const { counts, unreadChatIds } = useUnreadBadges();

  const displayName = user?.name || user?.email?.split("@")[0] || "Guest";
  const handle = user?.email?.split("@")[0] || (isDemo ? "demo" : "");

  // Groups are separated by a divider, like GitHub's account menu.
  const groups = [];
  if (!isDemo) {
    groups.push([{ id: "profile", icon: UserCircleIcon, label: "Profile" }]);
  }
  const mainItems = [
    { id: "dashboard", icon: ChartBarIcon, label: "Dashboard" },
    { id: "chat", icon: ChatBubbleLeftRightIcon, label: "Chat" },
    { id: "notes", icon: DocumentTextIcon, label: "Notes" },
    { id: "documents", icon: BookOpenIcon, label: "Documents" },
    { id: "practicetest", icon: AcademicCapIcon, label: "Practice Tests" },
    { id: "performance", icon: TrophyIcon, label: "Performance" },
    { id: "history", icon: ClockIcon, label: "History" },
  ];
  // Account pages, shown by role (FR-AUTH-07). Demo sessions have no account.
  if (!isDemo) {
    mainItems.push({ id: "classrooms", icon: BuildingLibraryIcon, label: "Classrooms" });
    mainItems.push({ id: "courses", icon: RectangleStackIcon, label: "Courses" });
    mainItems.push({ id: "quizzes", icon: ClipboardDocumentCheckIcon, label: "Quizzes" });
  }
  groups.push(mainItems);

  const roleItems = [];
  // Teacher dashboard (FR-TDSH-01)
  if (!isDemo && hasRole("teacher", "admin")) {
    roleItems.push({ id: "teacher", icon: PresentationChartBarIcon, label: "Teacher Dashboard" });
  }
  if (hasRole("admin")) {
    roleItems.push({ id: "admin", icon: ShieldCheckIcon, label: "Admin" });
  }
  if (roleItems.length) groups.push(roleItems);

  const handleSignOut = async () => {
    await signOut();
    if (onNavigate) onNavigate("landing");
  };

  // Theme configurations
  const themes = {
    white: {
      bg: "bg-white",
      nameText: "text-gray-900",
      handleText: "text-gray-500",
      divider: "border-gray-200",
      activeButton: "bg-red-50 text-red-600",
      inactiveButton: "hover:bg-gray-100 text-gray-700",
      signOutButton: "hover:bg-red-50 text-gray-700 hover:text-red-600",
      toggleButton: "hover:bg-gray-100 text-gray-700",
      closeButton: "hover:bg-gray-100 text-gray-600",
    },
    red: {
      bg: "bg-gradient-to-b from-red-900 via-red-800 to-red-900",
      nameText: "text-white",
      handleText: "text-red-200",
      divider: "border-red-700",
      activeButton: "bg-red-700 text-white",
      inactiveButton: "hover:bg-red-700 text-red-100",
      signOutButton: "hover:bg-red-700 text-red-100",
      toggleButton: "hover:bg-red-700 text-red-100",
      closeButton: "hover:bg-red-700 text-white",
    },
  };

  const currentTheme = themes[theme] || themes.white;

  const itemClass = (extra) =>
    `w-full flex items-center rounded-lg text-sm font-medium transition-colors ${
      sidebarOpen ? "px-3 py-2 space-x-3" : "p-3 justify-center"
    } ${extra}`;

  return (
    <>
      {!isControlled && (
        <div
          aria-hidden="true"
          className={`hidden lg:block flex-shrink-0 transition-all duration-300 ${
            sidebarOpen ? "w-64" : "w-16"
          }`}
        />
      )}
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
        <div className={`h-full flex flex-col ${sidebarOpen ? "p-4" : "p-1"}`}>
          {/* Identity: avatar + name + handle (GitHub-style header) */}
          <div
            className={`flex items-center pb-4 border-b ${currentTheme.divider} ${
              sidebarOpen ? "justify-between" : "flex-col-reverse gap-2 pt-1"
            }`}
          >
            <div className={`flex items-center min-w-0 ${sidebarOpen ? "space-x-3" : ""}`}>
              <Avatar
                src={null}
                alt={`${displayName}'s avatar`}
                size={sidebarOpen ? "w-10 h-10" : "w-8 h-8"}
                fallbackText={displayName[0].toUpperCase()}
                className="flex-shrink-0"
              />
              {sidebarOpen && (
                <div className="min-w-0">
                  <p className={`text-sm font-semibold truncate ${currentTheme.nameText}`}>
                    {displayName}
                  </p>
                  {handle && (
                    <p className={`text-xs truncate ${currentTheme.handleText}`}>
                      {handle}
                    </p>
                  )}
                </div>
              )}
            </div>
            <div className="flex items-center flex-shrink-0">
              {sidebarOpen && (
                <button
                  onClick={() => setSidebarOpen(false)}
                  className={`lg:hidden p-2 ${currentTheme.closeButton} rounded-lg`}
                  aria-label="Close sidebar"
                >
                  <XMarkIcon className="w-5 h-5" />
                </button>
              )}
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className={`hidden lg:flex items-center justify-center p-1.5 ${currentTheme.toggleButton} rounded-lg`}
                title={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
                aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="3.5" y="5" width="17" height="14" rx="1.5" strokeWidth="1.8" />
                  <path d="M9 5v14" strokeWidth="1.8" />
                </svg>
              </button>
            </div>
          </div>

          {/* Navigation groups */}
          <nav className="flex-1 overflow-y-auto">
            {groups.map((items, gi) => (
              <div
                key={gi}
                className={`py-2 space-y-0.5 ${
                  gi > 0 ? `border-t ${currentTheme.divider}` : ""
                }`}
              >
                {items.map((item) => {
                  const Icon = item.icon;
                  const isActive = currentPage === item.id;
                  const badge = counts[item.id] || 0;
                  // With unread replies, Chat opens the chat that has them.
                  const target =
                    item.id === "chat" && unreadChatIds.length
                      ? `chat/${encodeURIComponent(unreadChatIds[unreadChatIds.length - 1])}`
                      : item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => onNavigate && onNavigate(target)}
                      className={itemClass(
                        isActive ? currentTheme.activeButton : currentTheme.inactiveButton
                      )}
                      title={badge ? `${item.label} (${badge} unread)` : item.label}
                    >
                      <span className="relative flex-shrink-0">
                        <Icon className="w-5 h-5" />
                        <UnreadBadge count={badge} className="absolute -top-2.5 -right-3" />
                      </span>
                      {sidebarOpen && <span>{item.label}</span>}
                    </button>
                  );
                })}
              </div>
            ))}
          </nav>

          {/* Sign out, always last */}
          {user && (
            <div className={`pt-2 border-t ${currentTheme.divider}`}>
              <button
                onClick={handleSignOut}
                className={itemClass(currentTheme.signOutButton)}
                title="Sign out"
              >
                <ArrowRightStartOnRectangleIcon className="w-5 h-5 flex-shrink-0" />
                {sidebarOpen && <span>Sign out</span>}
              </button>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
