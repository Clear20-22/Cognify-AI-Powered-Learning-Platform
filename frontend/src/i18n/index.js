// i18n setup (M1, W16): Bangla / English UI.
// Usage in a component:
//   import { useTranslation } from "react-i18next";
//   const { t } = useTranslation();
//   <button>{t("common.save")}</button>
// Each owner adds their own keys under their own top-level section
// (e.g. "assignments": {...}) in BOTH locales/en.json and locales/bn.json.
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import bn from "./locales/bn.json";

export const LANGUAGES = [
  { code: "en", label: "EN", name: "English" },
  { code: "bn", label: "বাং", name: "বাংলা" },
];
export const LANGUAGE_STORAGE_KEY = "cognify.language";

function initialLanguage() {
  try {
    const saved = localStorage.getItem(LANGUAGE_STORAGE_KEY);
    if (LANGUAGES.some((l) => l.code === saved)) return saved;
  } catch {
    // localStorage unavailable (private mode): fall back to English
  }
  return "en";
}

i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, bn: { translation: bn } },
  lng: initialLanguage(),
  fallbackLng: "en", // a missing Bangla key shows the English text
  interpolation: { escapeValue: false }, // React already escapes
});

function applyLanguage(lng) {
  if (typeof document !== "undefined") document.documentElement.lang = lng;
  try {
    localStorage.setItem(LANGUAGE_STORAGE_KEY, lng);
  } catch {
    // ignore
  }
}
applyLanguage(i18n.language);
i18n.on("languageChanged", applyLanguage);

export default i18n;
