import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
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
  Cog6ToothIcon,
  ChevronDownIcon,
} from "@heroicons/react/24/outline";
import { useAuth } from "../hooks/useAuth.jsx";
import Avatar from "./Avatar";
import { useUnreadBadges } from "../hooks/useUnreadBadges.jsx";
import UnreadBadge from "./UnreadBadge";
import LanguageSwitcher from "./LanguageSwitcher";
import OnboardingTour from "./OnboardingTour";
import { clearTourReminder } from "../onboarding/tourStore";
import { useTranslation } from "react-i18next";

// GitHub-style account sidebar:
//   identity (avatar + name) -> Profile -> app pages -> role pages -> Sign out
// The live quiz bar (Masum's LiveQuizNavigation) sits at the top of every page with
// "Class updates" on its right. Keep the fixed language switch just below that bar
// while it is on screen, and at the top once it has scrolled away.
function useBelowLiveBarTop(enabled) {
  const [top, setTop] = useState(12);
  useEffect(() => {
    if (!enabled) return undefined;
    const update = () => {
      const bar = document.querySelector('nav[aria-label="Classroom live quiz"]')?.parentElement;
      const bottom = bar ? bar.getBoundingClientRect().bottom : 0;
      setTop(Math.max(12, Math.round(bottom) + 8));
    };
    update();
    const late = window.setTimeout(update, 300); // the bar can render just after us
    window.addEventListener("scroll", update, { passive: true, capture: true });
    window.addEventListener("resize", update);
    return () => {
      window.clearTimeout(late);
      window.removeEventListener("scroll", update, { capture: true });
      window.removeEventListener("resize", update);
    };
  }, [enabled]);
  return top;
}

// Every page renders its own Sidebar, so it remounts on each navigation.
// Keep the menu's scroll position here so it doesn't jump back to the top.
let savedNavScroll = 0;

function Sidebar({
  sidebarOpen: sidebarOpenProp,
  setSidebarOpen: setSidebarOpenProp,
  onNavigate,
  currentPage: currentPageProp,
  theme = "white",
}) {
  const { user, hasRole, isDemo, signOut } = useAuth();
  const { t } = useTranslation();
  // Pages that do not pass sidebarOpen/setSidebarOpen (e.g. Courses) get a
  // self-managed sidebar plus a spacer so their content is not hidden under it.
  const isControlled = typeof setSidebarOpenProp === "function";
  const [ownOpen, setOwnOpen] = useState(true);
  const sidebarOpen = isControlled ? sidebarOpenProp : ownOpen;
  const setSidebarOpen = isControlled ? setSidebarOpenProp : setOwnOpen;
  const { counts, unreadChatIds } = useUnreadBadges();
  const { pathname } = useLocation();
  const urlPage = pathname.split("/")[1] || "";
  const switchTop = useBelowLiveBarTop(urlPage !== "settings" && currentPageProp !== "settings");
  const navRef = useRef(null);
  useLayoutEffect(() => {
    if (navRef.current) navRef.current.scrollTop = savedNavScroll;
  }, []);

  const displayName = user?.name || user?.email?.split("@")[0] || t("common.guest");
  const handle = user?.email?.split("@")[0] || (isDemo ? "demo" : "");

  // Sections (with a heading) hold subsections (with a small label) that hold
  // items. Untitled sections/subsections render just their items.
  const item = (id, icon) => ({ id, icon, label: t(`nav.${id}`) });
  const sections = [
    { key: "home", sub: [{ items: [item("dashboard", ChartBarIcon)] }] },
    {
      key: "study",
      title: t("nav.sectionStudy"),
      sub: [
        {
          title: t("nav.subLearn"),
          items: [
            item("chat", ChatBubbleLeftRightIcon),
            item("notes", DocumentTextIcon),
            item("documents", BookOpenIcon),
          ],
        },
        { title: t("nav.subPractice"), items: [item("practicetest", AcademicCapIcon)] },
        {
          title: t("nav.subProgress"),
          items: [item("performance", TrophyIcon), item("history", ClockIcon)],
        },
      ],
    },
  ];
  // Account pages, shown by role (FR-AUTH-07). Demo sessions have no account.
  if (!isDemo) {
    sections.push({
      key: "classes",
      title: t("nav.sectionClasses"),
      sub: [
        {
          items: [
            item("classrooms", BuildingLibraryIcon),
            item("courses", RectangleStackIcon),
            item("quizzes", ClipboardDocumentCheckIcon),
          ],
        },
      ],
    });
  }
  const roleItems = [];
  // Teacher dashboard (FR-TDSH-01)
  if (!isDemo && hasRole("teacher", "admin")) roleItems.push(item("teacher", PresentationChartBarIcon));
  if (hasRole("admin")) roleItems.push(item("admin", ShieldCheckIcon));
  if (roleItems.length) {
    sections.push({ key: "teaching", title: t("nav.sectionTeaching"), sub: [{ items: roleItems }] });
  }
  const accountItems = isDemo ? [] : [item("profile", UserCircleIcon)];
  accountItems.push(item("settings", Cog6ToothIcon));
  sections.push({ key: "account", title: t("nav.sectionAccount"), sub: [{ items: accountItems }] });

  // Collapsed sections are remembered between visits. The section holding the
  // current page always stays open.
  const [closed, setClosed] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("sidebar.closedSections") || "[]");
    } catch {
      return [];
    }
  });
  const toggleSection = (key) => {
    const next = closed.includes(key) ? closed.filter((k) => k !== key) : [...closed, key];
    setClosed(next);
    try {
      localStorage.setItem("sidebar.closedSections", JSON.stringify(next));
    } catch {
      /* storage unavailable */
    }
  };

  const handleSignOut = async () => {
    clearTourReminder(); // "Remind me later" shows the tour prompt again at next login
    await signOut();
    if (onNavigate) onNavigate("landing");
  };

  // Active item: taken from the URL (so pages that don't pass currentPage, e.g.
  // Courses, still highlight), falling back to the prop for sub-pages like /studypatterns.
  const itemIds = sections.flatMap((sec) => sec.sub.flatMap((sub) => sub.items.map((i) => i.id)));
  const currentPage = itemIds.includes(urlPage) ? urlPage : currentPageProp || "dashboard";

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
      {/* Product tour (M4): mounted here because the Sidebar is on every app page */}
      <OnboardingTour />
      {/* Language switch (M1): fixed top-right, below the live quiz bar, on every page
          that has the sidebar except Settings, which has its own Language section */}
      {currentPage !== "settings" && (
        <div
          data-tour="language-switch"
          className="fixed right-4 z-[60] shadow-sm rounded-lg"
          style={{ top: switchTop }}
        >
          <LanguageSwitcher />
        </div>
      )}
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
                alt={t("nav.avatarAlt", { name: displayName })}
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
                  aria-label={t("nav.closeSidebar")}
                >
                  <XMarkIcon className="w-5 h-5" />
                </button>
              )}
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className={`hidden lg:flex items-center justify-center p-1.5 ${currentTheme.toggleButton} rounded-lg`}
                title={sidebarOpen ? t("nav.collapseSidebar") : t("nav.expandSidebar")}
                aria-label={sidebarOpen ? t("nav.collapseSidebar") : t("nav.expandSidebar")}
              >
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <rect x="3.5" y="5" width="17" height="14" rx="1.5" strokeWidth="1.8" />
                  <path d="M9 5v14" strokeWidth="1.8" />
                </svg>
              </button>
            </div>
          </div>

          {/* Navigation groups */}
          <nav
            ref={navRef}
            onScroll={(e) => {
              savedNavScroll = e.currentTarget.scrollTop;
            }}
            className="flex-1 overflow-y-auto"
          >
            {sections.map((section, si) => {
              const hasActive = section.sub.some((s) => s.items.some((i) => i.id === currentPage));
              const open = !section.title || hasActive || !closed.includes(section.key);
              return (
              <div
                key={section.key}
                className={`py-2 ${si > 0 ? `border-t ${currentTheme.divider}` : ""}`}
              >
                {section.title && sidebarOpen && (
                  <button
                    type="button"
                    onClick={() => toggleSection(section.key)}
                    aria-expanded={open}
                    aria-label={t("nav.toggleSection", { label: section.title })}
                    className={`w-full flex items-center justify-between px-3 py-1 text-xs font-semibold uppercase tracking-wide ${currentTheme.handleText} hover:opacity-80`}
                  >
                    <span>{section.title}</span>
                    <ChevronDownIcon
                      className={`w-3.5 h-3.5 transition-transform ${open ? "" : "-rotate-90"}`}
                    />
                  </button>
                )}
                {(open || !sidebarOpen) &&
                  section.sub.map((sub, ui) => (
                <div key={ui} className="space-y-0.5">
                {sub.title && sidebarOpen && (
                  <p className={`pl-4 pr-3 pt-2 pb-0.5 text-[11px] ${currentTheme.handleText}`}>
                    {sub.title}
                  </p>
                )}
                {sub.items.map((item) => {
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
                      data-tour={`nav-${item.id}`}
                      onClick={() => onNavigate && onNavigate(target)}
                      className={itemClass(
                        isActive ? currentTheme.activeButton : currentTheme.inactiveButton
                      )}
                      title={badge ? t("nav.unread", { label: item.label, count: badge }) : item.label}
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
              </div>
              );
            })}
          </nav>

          {/* Sign out, always last */}
          {user && (
            <div className={`pt-2 border-t ${currentTheme.divider}`}>
              <button
                onClick={handleSignOut}
                className={itemClass(currentTheme.signOutButton)}
                title={t("nav.signOut")}
              >
                <ArrowRightStartOnRectangleIcon className="w-5 h-5 flex-shrink-0" />
                {sidebarOpen && <span>{t("nav.signOut")}</span>}
              </button>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}

export default Sidebar;
