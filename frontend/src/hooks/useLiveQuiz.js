import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "./useAuth.jsx";

const API_URL = (import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(/\/$/, "");
const ROOM_PATTERN = /^[A-Z0-9]{6}$/;

function socketUrl(path) {
  const url = new URL(`${API_URL}${path}`, window.location.origin);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

function restoreRoom(key) {
  try {
    return sessionStorage.getItem(key) || "";
  } catch {
    return "";
  }
}

function deadlineTime(value) {
  if (typeof value === "number") return value < 1e12 ? value * 1000 : value;
  return value ? new Date(value).getTime() : null;
}

/** FR-RT-07: one private notification stream mounted by the app navigation. */
export function useLiveNotifications() {
  const { user } = useAuth();
  const token = localStorage.getItem("access_token");
  const userId = user?.id;
  const eligible = ["student", "teacher"].includes(user?.role) && Boolean(token && token !== "demo-token");
  const [updates, setUpdates] = useState({ userId, notifications: [], connection: "disconnected", error: "", clearing: false });
  const clearingRef = useRef(null);
  const identityRef = useRef(null);
  identityRef.current = `${userId || ""}:${token || ""}`;

  useEffect(() => {
    setUpdates({ userId, notifications: [], connection: "connecting", error: "", clearing: false });
    if (!userId || !eligible) return undefined;
    let stopped = false;
    let retries = 0;
    let retryTimer;
    let authenticationTimer;
    let socket;
    const connect = () => {
      const currentSocket = new WebSocket(socketUrl("/ws/notifications"));
      socket = currentSocket;
      currentSocket.onopen = () => {
        if (stopped || socket !== currentSocket) return;
        currentSocket.send(JSON.stringify({ type: "authenticate", token }));
        authenticationTimer = setTimeout(() => currentSocket.close(), 10000);
      };
      currentSocket.onmessage = (event) => {
        if (stopped || socket !== currentSocket) return;
        try {
          const message = JSON.parse(event.data);
          clearTimeout(authenticationTimer);
          retries = 0;
          const incoming = message.type === "notification" ? [message.notification] : message.type === "notifications" ? message.notifications || [] : null;
          if (incoming) setUpdates((previous) => {
            const existing = message.type === "notifications" ? [] : previous.userId === userId ? previous.notifications : [];
            const byId = new Map(existing.map((item) => [item.id, item]));
            incoming.filter((item) => item?.id).forEach((item) => byId.set(item.id, item));
            return { ...previous, userId, connection: "connected", error: "", notifications: [...byId.values()].sort((left, right) => new Date(right.created_at || 0) - new Date(left.created_at || 0)).slice(0, 50) };
          });
          if (message.type === "error") setUpdates((previous) => ({ ...previous, error: message.message || "Class updates are unavailable." }));
          if (message.type === "ping") currentSocket.send(JSON.stringify({ type: "pong" }));
        } catch {
          // Ignore malformed messages without interrupting a classroom session.
        }
      };
      currentSocket.onclose = (event) => {
        clearTimeout(authenticationTimer);
        if (stopped || socket !== currentSocket) return;
        const retryable = ![1008, 4001, 4003, 4401, 4403].includes(event.code);
        setUpdates((previous) => ({ ...previous, connection: retryable ? "reconnecting" : "disconnected",
          error: retryable ? previous.error : "Class updates disconnected. Refresh or sign in again." }));
        if (retryable) retryTimer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 10000));
      };
    };
    connect();
    return () => {
      stopped = true;
      clearTimeout(retryTimer);
      clearTimeout(authenticationTimer);
      clearingRef.current?.controller.abort();
      clearingRef.current = null;
      socket?.close();
    };
  }, [userId, token, eligible]);

  const clearNotifications = useCallback(async () => {
    if (!eligible || !userId || updates.userId !== userId || clearingRef.current) return false;
    const notificationIds = updates.notifications.map((item) => item.id);
    if (!notificationIds.length) return true;
    const operation = { identity: identityRef.current, controller: new AbortController() };
    clearingRef.current = operation;
    const timeout = setTimeout(() => operation.controller.abort(), 10000);
    setUpdates((previous) => ({ ...previous, clearing: true, error: "" }));
    try {
      const response = await fetch(`${API_URL}/api/live/notifications/dismiss`, {
        method: "POST", signal: operation.controller.signal,
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ notification_ids: notificationIds }),
      });
      if (!response.ok) throw new Error("Class updates could not be cleared. Please retry.");
      if (clearingRef.current !== operation || identityRef.current !== operation.identity) return false;
      const dismissed = new Set(notificationIds);
      setUpdates((previous) => ({ ...previous, notifications: previous.notifications.filter((item) => !dismissed.has(item.id)) }));
      return true;
    } catch (clearError) {
      if (clearingRef.current === operation && identityRef.current === operation.identity) {
        setUpdates((previous) => ({ ...previous, error: clearError.name === "AbortError" ? "Clearing updates timed out. Please retry." : clearError.message }));
      }
      return false;
    } finally {
      clearTimeout(timeout);
      if (clearingRef.current === operation) {
        clearingRef.current = null;
        setUpdates((previous) => ({ ...previous, clearing: false }));
      }
    }
  }, [eligible, userId, token, updates.userId, updates.notifications]);

  return {
    notifications: eligible && userId && updates.userId === userId ? updates.notifications : [],
    clearNotifications,
    clearingNotifications: updates.userId === userId && updates.clearing,
    notificationConnection: updates.userId === userId ? updates.connection : "disconnected",
    notificationError: updates.userId === userId ? updates.error : "",
  };
}

/** FR-RT-01..07: authenticated room state, acknowledgements and reconnects. */
export function useLiveQuiz({ initialRoomCode = "" } = {}) {
  const { user } = useAuth();
  const token = localStorage.getItem("access_token");
  const authenticated = Boolean(user && token && token !== "demo-token");
  const storageKey = `cognify-live-room:${user?.id || "guest"}`;
  const [room, setRoom] = useState(() => ({ owner: storageKey, code: initialRoomCode || restoreRoom(storageKey) }));
  const roomCode = room.owner === storageKey ? room.code : restoreRoom(storageKey);
  const setRoomCode = useCallback((code) => setRoom({ owner: storageKey, code }), [storageKey]);
  const [session, setSession] = useState(null);
  const [connection, setConnection] = useState("disconnected");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pendingAnswer, setPendingAnswer] = useState(null);
  const [actionPending, setActionPending] = useState(false);
  const [now, setNow] = useState(Date.now);
  const [reconnectKey, setReconnectKey] = useState(0);
  const socketRef = useRef(null);
  const sessionOwnerRef = useRef(storageKey);
  const answerTimerRef = useRef(null);
  const pendingRef = useRef(null);
  const actionTimerRef = useRef(null);
  const actionPendingRef = useRef(null);
  const createRequestRef = useRef(null);

  const clearAction = useCallback(() => {
    clearTimeout(actionTimerRef.current);
    actionPendingRef.current = null;
    setActionPending(false);
  }, []);

  const clearPending = useCallback(() => {
    clearTimeout(answerTimerRef.current);
    pendingRef.current = null;
    setPendingAnswer(null);
  }, []);

  useEffect(() => {
    setSession(null);
    setConnection("disconnected");
    setError("");
    setBusy(false);
    clearPending();
    clearAction();
    return () => {
      createRequestRef.current?.controller.abort();
      createRequestRef.current = null;
    };
  }, [storageKey, authenticated, token, clearPending, clearAction]);

  useEffect(() => {
    if (room.owner !== storageKey) return;
    try {
      if (roomCode) sessionStorage.setItem(storageKey, roomCode);
      else sessionStorage.removeItem(storageKey);
    } catch {
      // The active connection still works when browser storage is unavailable.
    }
  }, [roomCode, room.owner, storageKey]);

  useEffect(() => {
    if (!authenticated || !ROOM_PATTERN.test(roomCode)) return undefined;
    let stopped = false;
    let retries = 0;
    let retryTimer;
    let authenticationTimer;
    let socket;
    const connect = () => {
      clearPending();
      clearAction();
      setConnection(retries ? "reconnecting" : "connecting");
      const currentSocket = new WebSocket(socketUrl(`/ws/live/${roomCode}`));
      socket = currentSocket;
      socketRef.current = currentSocket;
      currentSocket.onopen = () => {
        if (stopped || socketRef.current !== currentSocket) return;
        currentSocket.send(JSON.stringify({ type: "authenticate", token }));
        authenticationTimer = setTimeout(() => currentSocket.close(), 10000);
      };
      currentSocket.onmessage = (event) => {
        if (stopped || socketRef.current !== currentSocket) return;
        let message;
        try {
          message = JSON.parse(event.data);
        } catch {
          return;
        }
        if (message.type === "state") {
          clearTimeout(authenticationTimer);
          retries = 0;
          sessionOwnerRef.current = storageKey;
          setSession(message.session);
          setNow(Date.now());
          setConnection("connected");
          setError("");
          const pendingAction = actionPendingRef.current;
          if (pendingAction && (message.session.status === "finished" || (pendingAction.type === "advance" && message.session.question_index > pendingAction.question_index))) clearAction();
          if (!pendingRef.current || message.session.question?.id !== pendingRef.current.questionId || message.session.submitted_answer != null) clearPending();
        } else if (message.type === "participant_joined") {
          setSession((previous) => {
            if (!previous || !message.participant || typeof message.participant.user_id !== "string") return previous;
            const leaderboard = previous.leaderboard || [];
            const exists = leaderboard.some((entry) => entry.user_id === message.participant.user_id);
            return {
              ...previous,
              participant_count: Number.isInteger(message.participant_count) ? message.participant_count : previous.participant_count,
              leaderboard: exists ? leaderboard : [...leaderboard, { ...message.participant, rank: leaderboard.length + 1 }],
            };
          });
        } else if (message.type === "answer_accepted") {
          if (pendingRef.current?.questionId === message.question_id) clearPending();
          setSession((previous) => previous?.question?.id === message.question_id ? { ...previous, submitted_answer: message.answer } : previous);
        } else if (message.type === "ping") {
          currentSocket.send(JSON.stringify({ type: "pong" }));
        } else if (message.type === "error") {
          setError(message.message || "The live quiz request could not be completed.");
          clearPending();
          clearAction();
        }
      };
      currentSocket.onerror = () => {
        if (stopped || socketRef.current !== currentSocket) return;
        setError("Connection interrupted. Your score is saved in this room; reconnecting…");
      };
      currentSocket.onclose = (event) => {
        clearTimeout(authenticationTimer);
        if (stopped || socketRef.current !== currentSocket) return;
        clearPending();
        clearAction();
        if ([1008, 4001, 4003, 4004, 4401, 4403, 4404].includes(event.code)) {
          setConnection("disconnected");
          setError((previous) => previous || "This room is unavailable or your sign-in has expired.");
          return;
        }
        setConnection("reconnecting");
        retryTimer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 10000));
      };
    };
    connect();
    return () => {
      stopped = true;
      clearTimeout(retryTimer);
      clearTimeout(authenticationTimer);
      clearTimeout(answerTimerRef.current);
      clearTimeout(actionTimerRef.current);
      socket?.close();
      if (socketRef.current === socket) socketRef.current = null;
    };
  }, [authenticated, roomCode, token, reconnectKey, storageKey, clearPending, clearAction]);

  useEffect(() => {
    if (!session?.question?.deadline || session.status !== "active") return undefined;
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, [session?.question?.deadline, session?.status]);

  const request = useCallback(async (path, body, controller = new AbortController()) => {
    if (!authenticated) throw new Error("Sign in with your account to use live quizzes. Demo accounts cannot join.");
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(`${API_URL}${path}`, {
        method: body === undefined ? "GET" : "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
        signal: controller.signal,
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : data.detail?.message || data.message || `Request failed (${response.status}).`);
      return data;
    } catch (requestError) {
      if (requestError.name === "AbortError") throw new Error("The request timed out. Please try again.");
      throw requestError;
    } finally {
      clearTimeout(timer);
    }
  }, [authenticated, token]);

  const joinRoom = useCallback((code) => {
    const normalized = code.trim().toUpperCase();
    if (!ROOM_PATTERN.test(normalized)) {
      setError("Enter a 6-character room code using letters and numbers.");
      return false;
    }
    if (!authenticated) {
      setError("Sign in with your account to use live quizzes. Demo accounts cannot join.");
      return false;
    }
    setError("");
    clearPending();
    clearAction();
    setSession(null);
    setRoomCode(normalized);
    setReconnectKey((value) => value + 1);
    return true;
  }, [authenticated, clearPending, clearAction, setRoomCode]);

  const createSession = useCallback(async (data) => {
    if (createRequestRef.current) return null;
    const operation = { controller: new AbortController() };
    createRequestRef.current = operation;
    setBusy(true);
    setError("");
    try {
      const result = await request("/api/live/sessions", data, operation.controller);
      if (createRequestRef.current !== operation) return null;
      const created = result.session || result;
      clearPending();
      setSession(null);
      setRoomCode(created.room_code);
      setReconnectKey((value) => value + 1);
      return created;
    } catch (createError) {
      if (createRequestRef.current === operation) setError(createError.message);
      return null;
    } finally {
      if (createRequestRef.current === operation) {
        createRequestRef.current = null;
        setBusy(false);
      }
    }
  }, [request, clearPending, setRoomCode]);

  const sendAction = useCallback((message) => {
    if (connection !== "connected" || socketRef.current?.readyState !== WebSocket.OPEN) {
      setError("Wait for the room to reconnect, then try again.");
      return false;
    }
    setError("");
    try {
      socketRef.current.send(JSON.stringify(message));
      return true;
    } catch {
      setError("The connection closed. Reconnect and try again.");
      return false;
    }
  }, [connection]);

  const submitAnswer = useCallback((answer) => {
    if (!session?.question || session.submitted_answer != null || pendingRef.current) return;
    if (sendAction({ type: "answer", question_id: session.question.id, answer })) {
      pendingRef.current = { questionId: session.question.id, answer };
      setPendingAnswer(answer);
      answerTimerRef.current = setTimeout(() => {
        clearPending();
        setError("Answer confirmation was interrupted. Reconnect to check your saved answer.");
        socketRef.current?.close();
      }, 8000);
    }
  }, [session, sendAction, clearPending]);

  const leaveRoom = useCallback(() => {
    clearPending();
    clearAction();
    setRoomCode("");
    setSession(null);
    setConnection("disconnected");
    setError("");
  }, [clearPending, clearAction, setRoomCode]);

  const sendControl = useCallback((type) => {
    if (actionPendingRef.current) return;
    if (sendAction({ type })) {
      actionPendingRef.current = { type, question_index: session?.question_index, status: session?.status };
      setActionPending(true);
      actionTimerRef.current = setTimeout(() => {
        clearAction();
        setError("Room confirmation was interrupted. Reconnect to check the current question.");
        socketRef.current?.close();
      }, 8000);
    }
  }, [sendAction, clearAction, session?.question_index, session?.status]);

  const deadline = deadlineTime(session?.question?.deadline);
  const secondsLeft = deadline == null || Number.isNaN(deadline) ? null : Math.max(0, Math.ceil((deadline - now) / 1000));

  return {
    authenticated, roomCode, session: authenticated && sessionOwnerRef.current === storageKey ? session : null, connection, error, busy, pendingAnswer, actionPending, secondsLeft,
    joinRoom, createSession, submitAnswer, leaveRoom,
    advanceQuestion: () => sendControl("advance"),
    endSession: () => sendControl("end"),
    reconnect: () => setReconnectKey((value) => value + 1),
  };
}
