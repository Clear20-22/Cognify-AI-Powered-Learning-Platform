import React, { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Bars3Icon, Cog6ToothIcon, ChevronDownIcon, CheckIcon } from "@heroicons/react/24/outline";
import Sidebar from "./Sidebar";
import { startTour } from "../onboarding/tourStore";
import { useUserId } from "../hooks/useAuth.jsx";
import { LANGUAGES } from "../i18n";
import {
  TEXT_SIZES,
  NOTIFICATION_TYPES,
  DEFAULTS,
  loadPreferences,
  savePreferences,
  onPreferencesChange,
} from "../settings/preferences";

// Settings page (M1 language, M7 accessibility, M3 notifications, M4 onboarding).
// Layout: section heading + a card of rows, label/hint on the left, control on the right.

const Section = ({ title, description, children }) => (
  <section>
    <h2 className="text-sm font-semibold text-gray-900">{title}</h2>
    {description && <p className="text-xs text-gray-500 mt-0.5">{description}</p>}
    <div className="mt-3 bg-white rounded-lg border border-gray-200 divide-y divide-gray-100">
      {children}
    </div>
  </section>
);

const Row = ({ label, hint, htmlFor, children }) => (
  <div className="flex items-center justify-between gap-6 px-4 py-3">
    <div className="min-w-0">
      {htmlFor ? (
        <label htmlFor={htmlFor} className="text-sm text-gray-800">
          {label}
        </label>
      ) : (
        <p className="text-sm text-gray-800">{label}</p>
      )}
      {hint && <p className="text-xs text-gray-500 mt-0.5">{hint}</p>}
    </div>
    <div className="flex-shrink-0">{children}</div>
  </div>
);

const Toggle = ({ id, checked, onChange, label }) => (
  <button
    id={id}
    type="button"
    role="switch"
    aria-checked={checked}
    aria-label={label}
    onClick={() => onChange(!checked)}
    className={`relative inline-flex h-5 w-9 rounded-full transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-red-300 ${
      checked ? "bg-red-600" : "bg-gray-300"
    }`}
  >
    <span
      className={`inline-block h-4 w-4 mt-0.5 rounded-full bg-white shadow transform transition-transform ${
        checked ? "translate-x-4" : "translate-x-0.5"
      }`}
    />
  </button>
);

// App-styled dropdown (the native <select> list can't be coloured).
// Keyboard: Enter/Space/ArrowDown opens, arrows move, Enter selects, Esc closes.
const Select = ({ id, value, options, onChange }) => {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const ref = useRef(null);
  const current = options.find((o) => o.value === value) || options[0];

  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  const openList = () => {
    setActive(Math.max(0, options.findIndex((o) => o.value === value)));
    setOpen(true);
  };
  const choose = (o) => {
    onChange(o.value);
    setOpen(false);
  };
  const onKeyDown = (e) => {
    if (!open) {
      if (["Enter", " ", "ArrowDown", "ArrowUp"].includes(e.key)) {
        e.preventDefault();
        openList();
      }
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i - 1 + options.length) % options.length);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      choose(options[active]);
    } else if (e.key === "Escape" || e.key === "Tab") {
      setOpen(false);
    }
  };

  return (
    <div ref={ref} className="relative">
      <button
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => (open ? setOpen(false) : openList())}
        onKeyDown={onKeyDown}
        className={`flex items-center justify-between gap-2 min-w-[9rem] text-sm rounded-md border bg-white px-3 py-1.5 text-gray-800 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-red-200 ${
          open ? "border-red-400" : "border-gray-300 hover:border-gray-400"
        }`}
      >
        <span lang={current.lang}>{current.label}</span>
        <ChevronDownIcon
          className={`w-4 h-4 text-gray-500 transition-transform ${open ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>
      {open && (
        <ul
          role="listbox"
          aria-labelledby={id}
          className="absolute right-0 z-20 mt-1 w-full min-w-[9rem] rounded-md border border-gray-200 bg-white py-1 shadow-lg"
        >
          {options.map((o, i) => {
            const selected = o.value === value;
            return (
              <li
                key={o.value}
                role="option"
                aria-selected={selected}
                lang={o.lang}
                onMouseEnter={() => setActive(i)}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => choose(o)}
                className={`flex items-center justify-between px-3 py-1.5 text-sm cursor-pointer ${
                  i === active ? "bg-red-50" : ""
                } ${selected ? "text-red-600 font-medium" : "text-gray-700"}`}
              >
                {o.label}
                {selected && <CheckIcon className="w-4 h-4" aria-hidden="true" />}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};

const buttonClass =
  "text-sm font-medium border border-gray-300 rounded-md bg-white px-3 py-1.5 text-gray-800 hover:bg-gray-50";

function notificationState() {
  if (typeof window === "undefined" || !("Notification" in window)) return "unsupported";
  return Notification.permission; // "default" | "granted" | "denied"
}

function Settings({ onNavigate }) {
  const { t, i18n } = useTranslation();
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [prefs, setPrefs] = useState(loadPreferences);
  const [notif, setNotif] = useState(notificationState);
  const [message, setMessage] = useState("");
  const userId = useUserId();

  useEffect(() => onPreferencesChange(setPrefs), []);

  const update = (patch) => {
    const next = { ...prefs, ...patch };
    setPrefs(next);
    savePreferences(next);
  };

  const flash = (text) => {
    setMessage(text);
    window.setTimeout(() => setMessage(""), 3000);
  };

  const askNotifications = async () => {
    try {
      const result = await Notification.requestPermission();
      setNotif(result);
      if (result === "granted") {
        update({ notifications: true });
        new Notification("Cognify AI", { body: t("settings.notifications.testBody") });
      }
    } catch {
      setNotif(notificationState());
    }
  };

  const currentLang = i18n.resolvedLanguage || i18n.language;
  const enabledTypes = NOTIFICATION_TYPES.filter((k) => prefs.notificationTypes[k]).length;
  const allTypes = (on) => Object.fromEntries(NOTIFICATION_TYPES.map((k) => [k, on]));

  return (
    <div className="min-h-screen bg-gray-50">
      <nav className="bg-white border-b border-gray-200 sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 py-3 flex items-center gap-3">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="lg:hidden p-2 hover:bg-gray-100 rounded-lg transition-colors"
            aria-label={t("dashboard.openMenu")}
          >
            <Bars3Icon className="w-6 h-6 text-gray-700" />
          </button>
          <Cog6ToothIcon className="w-5 h-5 text-gray-600" aria-hidden="true" />
          <h1 className="text-lg font-semibold text-gray-900">{t("settings.title")}</h1>
        </div>
      </nav>

      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate}
        currentPage="settings"
      />

      <main
        className={`transition-all duration-300 px-6 py-8 ${
          sidebarOpen ? "lg:ml-64" : "lg:ml-16"
        }`}
      >
        <div className="max-w-2xl mx-auto space-y-8">
          <p className="text-sm text-gray-600">{t("settings.subtitle")}</p>

          {message && (
            <div
              role="status"
              className="rounded-md bg-green-50 border border-green-200 text-green-800 text-sm px-3 py-2"
            >
              {message}
            </div>
          )}

          {/* Language (M1) */}
          <Section title={t("settings.language.title")}>
            <Row
              label={t("settings.language.title")}
              hint={t("settings.language.description")}
              htmlFor="pref-language"
            >
              <Select
                id="pref-language"
                value={currentLang}
                onChange={(v) => i18n.changeLanguage(v)}
                options={LANGUAGES.map((l) => ({ value: l.code, label: l.name, lang: l.code }))}
              />
            </Row>
          </Section>

          {/* Accessibility (M7) */}
          <Section
            title={t("settings.accessibility.title")}
            description={t("settings.accessibility.description")}
          >
            <Row label={t("settings.accessibility.textSize")} htmlFor="pref-text-size">
              <Select
                id="pref-text-size"
                value={prefs.textSize}
                onChange={(v) => update({ textSize: v })}
                options={TEXT_SIZES.map((size) => ({
                  value: size,
                  label: t(`settings.accessibility.sizes.${size}`),
                }))}
              />
            </Row>
            <Row
              label={t("settings.accessibility.highContrast")}
              hint={t("settings.accessibility.highContrastHint")}
            >
              <Toggle
                id="pref-contrast"
                label={t("settings.accessibility.highContrast")}
                checked={prefs.highContrast}
                onChange={(v) => update({ highContrast: v })}
              />
            </Row>
            <Row
              label={t("settings.accessibility.reduceMotion")}
              hint={t("settings.accessibility.reduceMotionHint")}
            >
              <Toggle
                id="pref-motion"
                label={t("settings.accessibility.reduceMotion")}
                checked={prefs.reduceMotion}
                onChange={(v) => update({ reduceMotion: v })}
              />
            </Row>
            <Row label={t("settings.accessibility.reset")}>
              <button
                type="button"
                onClick={() => {
                  update({
                    textSize: DEFAULTS.textSize,
                    highContrast: DEFAULTS.highContrast,
                    reduceMotion: DEFAULTS.reduceMotion,
                  });
                  flash(t("settings.accessibility.resetDone"));
                }}
                className={buttonClass}
              >
                {t("settings.accessibility.resetButton")}
              </button>
            </Row>
          </Section>

          {/* Notifications (M3) */}
          <Section
            title={t("settings.notifications.title")}
            description={t("settings.notifications.description")}
          >
            {notif === "granted" ? (
              <Row
                label={t("settings.notifications.toggle")}
                hint={
                  prefs.notifications
                    ? t("settings.notifications.onCount", {
                        count: enabledTypes,
                        total: NOTIFICATION_TYPES.length,
                      })
                    : t("settings.notifications.offHint")
                }
              >
                <Toggle
                  id="pref-notifications"
                  label={t("settings.notifications.toggle")}
                  checked={prefs.notifications}
                  onChange={(v) => {
                    // Switching on with no type chosen would send nothing: choose all.
                    update(
                      v && enabledTypes === 0
                        ? { notifications: true, notificationTypes: allTypes(true) }
                        : { notifications: v }
                    );
                    flash(
                      t(v ? "settings.notifications.turnedOn" : "settings.notifications.turnedOff")
                    );
                  }}
                />
              </Row>
            ) : (
              <Row
                label={t("settings.notifications.toggle")}
                hint={
                  notif === "denied"
                    ? t("settings.notifications.deniedHint")
                    : t(`settings.notifications.status.${notif}`)
                }
              >
                {notif === "default" && (
                  <button type="button" onClick={askNotifications} className={buttonClass}>
                    {t("settings.notifications.allow")}
                  </button>
                )}
              </Row>
            )}
          </Section>

          {/* Notification types: only while notifications are on */}
          {notif === "granted" && prefs.notifications && (
            <section className="-mt-4">
              <div className="flex items-end justify-between gap-4">
                <div>
                  <h3 className="text-sm font-semibold text-gray-900">
                    {t("settings.notifications.chooseTitle")}
                  </h3>
                  <p className="text-xs text-gray-500 mt-0.5">
                    {t("settings.notifications.chooseHint")}
                  </p>
                </div>
                <div className="flex items-center gap-3 text-xs font-medium flex-shrink-0">
                  <button
                    type="button"
                    onClick={() => update({ notificationTypes: allTypes(true) })}
                    disabled={enabledTypes === NOTIFICATION_TYPES.length}
                    className="text-red-600 hover:underline disabled:text-gray-400 disabled:no-underline"
                  >
                    {t("settings.notifications.selectAll")}
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      update({ notificationTypes: allTypes(false), notifications: false })
                    }
                    className="text-gray-600 hover:underline"
                  >
                    {t("settings.notifications.clearAll")}
                  </button>
                </div>
              </div>
              <fieldset className="mt-3 bg-white rounded-lg border border-gray-200 divide-y divide-gray-100">
                <legend className="sr-only">{t("settings.notifications.chooseTitle")}</legend>
                {NOTIFICATION_TYPES.map((type) => (
                  <label
                    key={type}
                    htmlFor={`pref-notify-${type}`}
                    className="flex items-start gap-3 px-4 py-3 cursor-pointer hover:bg-gray-50"
                  >
                    <input
                      id={`pref-notify-${type}`}
                      type="checkbox"
                      checked={!!prefs.notificationTypes[type]}
                      onChange={(e) => {
                        const types = { ...prefs.notificationTypes, [type]: e.target.checked };
                        // Nothing chosen means notifications are off.
                        const anyOn = NOTIFICATION_TYPES.some((k) => types[k]);
                        update({ notificationTypes: types, notifications: anyOn });
                      }}
                      className="mt-0.5 h-4 w-4 rounded border-gray-300 accent-red-600 cursor-pointer"
                    />
                    <span>
                      <span className="block text-sm text-gray-800">
                        {t(`settings.notifications.types.${type}.label`)}
                      </span>
                      <span className="block text-xs text-gray-500 mt-0.5">
                        {t(`settings.notifications.types.${type}.hint`)}
                      </span>
                    </span>
                  </label>
                ))}
              </fieldset>
            </section>
          )}

          {/* Onboarding (M4) */}
          <Section title={t("settings.onboarding.title")}>
            <Row
              label={t("settings.onboarding.title")}
              hint={t("settings.onboarding.description")}
            >
              <button
                type="button"
                onClick={() => startTour(userId)}
                className={buttonClass}
              >
                {t("settings.onboarding.replay")}
              </button>
            </Row>
          </Section>
        </div>
      </main>
    </div>
  );
}

export default Settings;
