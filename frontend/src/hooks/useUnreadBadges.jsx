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
 * Read state is kept on the server (M5), so it is the same on every device.
 * Changes show at once and are sent to the server in the background. Read
 * state a browser kept in localStorage before M5 is uploaded once, then removed.
 * Demo sessions have no account: their read state lives only in memory.
 */

const POLL_MS = 60_000;
const UnreadBadgesContext = createContext(null);

const storageKey = (userId, kind) => `cognify:unread:${kind}:${userId}`;

// Read state saved by this browser before M5, removed once it is on the server.
function takeLegacyState(userId) {
  try {
    const chats = JSON.parse(localStorage.getItem(storageKey(userId, "chats")) || "{}");
    const announcements = JSON.parse(localStorage.getItem(storageKey(userId, "announcements")) || "[]");
    const hasData = Object.keys(chats || {}).length > 0 || (announcements || []).length > 0;
    return hasData ? { chats: chats || {}, announcements: announcements || [] } : null;
  } catch {
    return null;
  }
}

function clearLegacyState(userId) {
  try {
    localStorage.removeItem(storageKey(userId, "chats"));
    localStorage.removeItem(storageKey(userId, "announcements"));
  } catch {
    // Storage blocked: nothing to clear.
  }
}

// Server calls run in the background; a failed call only means this change is
// not synced, and the next load from the server corrects the badges.
const sync = (promise) => {
  promise.catch(() => {});
};

export function UnreadBadgesProvider({ children }) {
  const { user, isDemo } = useAuth();
  const userId = user?.id;

  // chat_id -> number of unread AI replies in that chat
  const [unreadChats, setUnreadChats] = useState({});
  // ids of announcements the user has already seen
  const [seenAnnouncements, setSeenAnnouncements] = useState([]);
  // classroom_id -> list of announcement ids (by others) currently in that classroom
  const [announcementsByClassroom, setAnnouncementsByClassroom] = useState({});

  const synced = Boolean(userId) && !isDemo;

  const applyServerState = useCallback((state) => {
    if (!state) return;
    setUnreadChats(state.chats || {});
    setSeenAnnouncements(state.announcements || []);
  }, []);

  const loadServerState = useCallback(async () => {
    if (!synced) return;
    try {
      applyServerState(await apiService.getReadState());
    } catch {
      // Offline or signed out: keep the badges we have.
    }
  }, [synced, applyServerState]);

  // Load the read state whenever the signed-in user changes.
  useEffect(() => {
    setUnreadChats({});
    setSeenAnnouncements([]);
    setAnnouncementsByClassroom({});
    if (!synced) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const legacy = takeLegacyState(userId);
        const state = legacy
          ? await apiService.mergeReadState(legacy.chats, legacy.announcements)
          : await apiService.getReadState();
        if (legacy) clearLegacyState(userId);
        if (!cancelled) applyServerState(state);
      } catch {
        // Server unreachable: start empty; the next poll loads the state.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [userId, synced, applyServerState]);

  // ---- Chat ----
  const addUnreadChatReply = useCallback(
    (chatId) => {
      if (!chatId || !userId) return;
      setUnreadChats((current) => ({ ...current, [chatId]: (current[chatId] || 0) + 1 }));
      if (synced) sync(apiService.addUnreadChatReply(chatId));
    },
    [userId, synced]
  );

  const markChatSeen = useCallback(
    (chatId) => {
      if (!chatId || !userId) return;
      setUnreadChats((current) => {
        if (!current[chatId]) return current;
        const next = { ...current };
        delete next[chatId];
        return next;
      });
      if (synced) sync(apiService.markChatSeen(chatId));
    },
    [userId, synced]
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
    // Polling also reloads the read state, so a chat opened or an announcement
    // seen on another device clears its badge here too.
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        refreshAnnouncements();
        loadServerState();
      }
    }, POLL_MS);
    const onFocus = () => {
      refreshAnnouncements();
      loadServerState();
    };
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [userId, isDemo, refreshAnnouncements, loadServerState]);

  const markAnnouncementsSeen = useCallback(
    (announcementIds) => {
      if (!userId || !announcementIds?.length) return;
      const seen = new Set(seenAnnouncements);
      const added = [...new Set(announcementIds.filter((id) => id && !seen.has(id)))];
      if (!added.length) return;
      setSeenAnnouncements((current) => [...new Set([...current, ...added])]);
      if (synced) sync(apiService.markAnnouncementsSeen(added));
    },
    [userId, synced, seenAnnouncements]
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
