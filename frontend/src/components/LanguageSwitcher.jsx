import React from "react";
import { useTranslation } from "react-i18next";
import { LANGUAGES } from "../i18n";

// EN | বাং toggle (M1). `compact` shows only the next language's label.
function LanguageSwitcher({ compact = false, className = "" }) {
  const { t, i18n } = useTranslation();
  const current = i18n.resolvedLanguage || i18n.language;

  if (compact) {
    const next = LANGUAGES.find((l) => l.code !== current) || LANGUAGES[0];
    return (
      <button
        type="button"
        onClick={() => i18n.changeLanguage(next.code)}
        className={`text-xs font-semibold rounded-md px-2 py-1 border border-current/30 ${className}`}
        title={`${t("common.language")}: ${next.name}`}
        aria-label={`${t("common.language")}: ${next.name}`}
      >
        {next.label}
      </button>
    );
  }

  return (
    <div
      role="group"
      aria-label={t("common.language")}
      className={`inline-flex rounded-lg border border-gray-300 overflow-hidden text-xs font-semibold ${className}`}
    >
      {LANGUAGES.map((l) => {
        const active = l.code === current;
        return (
          <button
            key={l.code}
            type="button"
            lang={l.code}
            aria-pressed={active}
            onClick={() => i18n.changeLanguage(l.code)}
            className={`px-3 py-1 transition-colors ${
              active ? "bg-red-600 text-white" : "bg-white text-gray-700 hover:bg-gray-100"
            }`}
            title={l.name}
          >
            {l.label}
          </button>
        );
      })}
    </div>
  );
}

export default LanguageSwitcher;
