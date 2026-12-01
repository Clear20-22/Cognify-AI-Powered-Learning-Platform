import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "./useAuth.jsx";
import { apiService } from "../services/apiService";

/**
 * Unread badges for the sidebar.
 *
 * - Chat: an AI reply that arrives after the user has left the chat page is
 *   "unread" until that chat is opened again.
 * - Classrooms: an announcement (posted by someone else) is "unread" until the
 *   user opens that classroom.
 *
 * Read state is kept per user in localStorage, so it survives reloads but is
 * per browser (not synced across devices).
 */

const POLL_MS = 60_000;
const UnreadBadgesContext = createContext(null);

const storageKey = (userId, kind) => `cognify:unread:${kind}:${userId}`;

function readStored(userId, kind, fallback) {
  if (!userId) return fallback;
  try {
    const raw = localStorage.getItem(storageKey(userId, kind));
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function writeStored(userId, kind, value) {
  if (!userId) return;
  try {
    localStorage.setItem(storageKey(userId, kind), JSON.stringify(value));
  } catch {
    // Storage full or blocked: badges still work for this session.
  }
}

export function UnreadBadgesProvider({ children }) {
  const { user, isDemo } = useAuth();
  const userId = user?.id;

  // chat_id -> number of unread AI replies in that chat
  const [unreadChats, setUnreadChats] = useState({});
  // ids of announcements the user has already seen
  const [seenAnnouncements, setSeenAnnouncements] = useState([]);
  // classroom_id -> list of announcement ids (by others) currently in that classroom
  const [announcementsByClassroom, setAnnouncementsByClassroom] = useState({});

  // Reload stored state whenever the signed-in user changes.
  useEffect(() => {
    setUnreadChats(readStored(userId, "chats", {}));
    setSeenAnnouncements(readStored(userId, "announcements", []));
    setAnnouncementsByClassroom({});
  }, [userId]);

  // ---- Chat ----
  const addUnreadChatReply = useCallback(
    (chatId) => {
      if (!chatId || !userId) return;
      setUnreadChats((current) => {
        const next = { ...current, [chatId]: (current[chatId] || 0) + 1 };
        writeStored(userId, "chats", next);
        return next;
      });
    },
    [userId]
  );

  const markChatSeen = useCallback(
    (chatId) => {
      if (!chatId || !userId) return;
      setUnreadChats((current) => {
        if (!current[chatId]) return current;
        const next = { ...current };
        delete next[chatId];
        writeStored(userId, "chats", next);
        return next;
      });
    },
    [userId]
  );

  // ---- Classrooms ----
  const refreshingRef = useRef(false);
  const refreshAnnouncements = useCallback(async () => {
    if (!userId || isDemo || refreshingRef.current) return;
    refreshingRef.current = true;
    try {
      const { classrooms = [] } = (await apiService.listClassrooms()) || {};
      const lists = await Promise.all(
        classrooms.map((classroom) =>
          apiService
            .listClassroomAnnouncements(classroom.id)
            .then((data) => [classroom.id, data?.announcements || []])
            .catch(() => [classroom.id, []])
        )
      );
      const byClassroom = {};
      lists.forEach(([classroomId, announcements]) => {
        byClassroom[classroomId] = announcements
          .filter((announcement) => announcement.teacher_id !== userId)
          .map((announcement) => announcement.id);
      });
      setAnnouncementsByClassroom(byClassroom);
    } catch {
      // Network/auth errors: keep the last known badges.
    } finally {
      refreshingRef.current = false;
    }
  }, [userId, isDemo]);

  useEffect(() => {
    if (!userId || isDemo) return undefined;
    refreshAnnouncements();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") refreshAnnouncements();
    }, POLL_MS);
    const onFocus = () => refreshAnnouncements();
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [userId, isDemo, refreshAnnouncements]);

  const markAnnouncementsSeen = useCallback(
    (announcementIds) => {
      if (!userId || !announcementIds?.length) return;
      setSeenAnnouncements((current) => {
        const seen = new Set(current);
        let changed = false;
        announcementIds.forEach((id) => {
          if (id && !seen.has(id)) {
            seen.add(id);
            changed = true;
          }
        });
        if (!changed) return current;
        const next = [...seen];
        writeStored(userId, "announcements", next);
        return next;
      });
    },
    [userId]
  );

  const value = useMemo(() => {
    const seen = new Set(seenAnnouncements);
    const unseenByClassroom = {};
    let classroomsTotal = 0;
    Object.entries(announcementsByClassroom).forEach(([classroomId, ids]) => {
      const count = ids.filter((id) => !seen.has(id)).length;
      if (count) {
        unseenByClassroom[classroomId] = count;
        classroomsTotal += count;
      }
    });

    const chatIds = Object.keys(unreadChats);
    const chatTotal = chatIds.reduce((sum, id) => sum + unreadChats[id], 0);

    return {
      counts: { chat: chatTotal, classrooms: classroomsTotal },
      unreadChatIds: chatIds,
      unseenByClassroom,
      addUnreadChatReply,
      markChatSeen,
      markAnnouncementsSeen,
      refreshAnnouncements,
    };
  }, [
    unreadChats,
    seenAnnouncements,
    announcementsByClassroom,
    addUnreadChatReply,
    markChatSeen,
    markAnnouncementsSeen,
    refreshAnnouncements,
  ]);

  return <UnreadBadgesContext.Provider value={value}>{children}</UnreadBadgesContext.Provider>;
}

const NOOP_BADGES = {
  counts: { chat: 0, classrooms: 0 },
  unreadChatIds: [],
  unseenByClassroom: {},
  addUnreadChatReply: () => {},
  markChatSeen: () => {},
  markAnnouncementsSeen: () => {},
  refreshAnnouncements: () => {},
};

export function useUnreadBadges() {
  return useContext(UnreadBadgesContext) || NOOP_BADGES;
}
