// Tour state shared across pages (M4). The tour moves between real pages, so its
// state lives here instead of inside a page component that unmounts on navigation.
import { useSyncExternalStore } from "react";
import { hasSeenOnboarding, markOnboardingSeen } from "../settings/preferences";

let state = { active: false, step: 0, userId: null };
const listeners = new Set();

function set(next) {
  state = { ...state, ...next };
  listeners.forEach((l) => l());
}

export const startTour = (userId) => set({ active: true, step: 0, userId });

// Tour prompt (popup that announces the tour). "Remind me later" hides it until
// the next login: the flag lives in sessionStorage and is cleared on sign out.
const LATER_KEY = "cognify.tourPrompt.later";
const laterKey = (userId) => `${LATER_KEY}:${userId || "anon"}`;

export function shouldShowTourPrompt(userId) {
  if (state.active || hasSeenOnboarding(userId)) return false;
  try {
    return sessionStorage.getItem(laterKey(userId)) !== "1";
  } catch {
    return true;
  }
}

export function remindTourLater(userId) {
  try {
    sessionStorage.setItem(laterKey(userId), "1");
  } catch {
    // ignore
  }
}

export function clearTourReminder() {
  try {
    Object.keys(sessionStorage)
      .filter((k) => k.startsWith(LATER_KEY))
      .forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // ignore
  }
}
export const goToStep = (step) => set({ step });
export function endTour() {
  markOnboardingSeen(state.userId);
  set({ active: false, step: 0 });
}

export function useTour() {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state
  );
}
