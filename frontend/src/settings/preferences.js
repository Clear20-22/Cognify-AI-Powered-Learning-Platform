// User display preferences (Settings page): accessibility (M7) and onboarding (M4).
// Saved in this browser and applied to <html> at startup and on every change.
import "./accessibility.css";

const KEY = "cognify.preferences";
export const ONBOARDING_KEY = "cognify.onboarding.done";
export const TEXT_SIZES = ["small", "normal", "large", "xlarge"];
const FONT_SCALE = { small: "87.5%", normal: "100%", large: "112.5%", xlarge: "125%" };
// Notification types the user can switch on/off one by one.
export const NOTIFICATION_TYPES = [
  "chat",
  "documents",
  "quizzes",
  "assignments",
  "marks",
  "classrooms",
];

export const DEFAULTS = {
  textSize: "normal",
  highContrast: false,
  reduceMotion: false,
  notifications: true, // in-app master switch; browser permission is separate
  notificationTypes: Object.fromEntries(NOTIFICATION_TYPES.map((k) => [k, true])),
};
const EVENT = "cognify:preferences";

export function loadPreferences() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
    return {
      ...DEFAULTS,
      ...saved,
      notificationTypes: { ...DEFAULTS.notificationTypes, ...(saved.notificationTypes || {}) },
    };
  } catch {
    return { ...DEFAULTS };
  }
}

export function applyPreferences(prefs) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.style.fontSize = FONT_SCALE[prefs.textSize] || FONT_SCALE.normal;
  root.classList.toggle("a11y-high-contrast", !!prefs.highContrast);
  root.classList.toggle("a11y-reduce-motion", !!prefs.reduceMotion);
}

export function savePreferences(prefs) {
  try {
    localStorage.setItem(KEY, JSON.stringify(prefs));
  } catch {
    // storage unavailable: still apply for this visit
  }
  applyPreferences(prefs);
  window.dispatchEvent(new CustomEvent(EVENT, { detail: prefs }));
}

export function onPreferencesChange(handler) {
  const fn = (e) => handler(e.detail);
  window.addEventListener(EVENT, fn);
  return () => window.removeEventListener(EVENT, fn);
}

// Anyone showing a browser notification (e.g. N6 push) must check this first:
// true only when the browser allows it, the master switch is on and, when a
// type is given (one of NOTIFICATION_TYPES), that type is on too.
//   if (canNotify("quizzes")) new Notification(...)
export function canNotify(type) {
  if (typeof window === "undefined" || !("Notification" in window)) return false;
  const prefs = loadPreferences();
  if (Notification.permission !== "granted" || !prefs.notifications) return false;
  return type ? prefs.notificationTypes[type] !== false : true;
}

// M4 start tour: remembered per user, so a new account on the same browser
// still gets the tour prompt.
const onboardingKey = (userId) => `${ONBOARDING_KEY}:${userId || "anon"}`;

export function hasSeenOnboarding(userId) {
  try {
    return localStorage.getItem(onboardingKey(userId)) === "1";
  } catch {
    return true; // storage unavailable: don't show it on every visit
  }
}

export function markOnboardingSeen(userId) {
  try {
    localStorage.setItem(onboardingKey(userId), "1");
  } catch {
    // ignore
  }
}

applyPreferences(loadPreferences());
