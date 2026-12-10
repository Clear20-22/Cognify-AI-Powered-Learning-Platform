# Bangla / English UI (i18n) — M1

Library: `i18next` + `react-i18next`. The language switch (EN | বাং) is in the Sidebar;
the choice is saved in `localStorage` (`cognify.language`) and sets `<html lang>`.

## Translate your own component
1. Add your keys under **your own** top-level section (e.g. `"assignments"`) in
   **both** `locales/en.json` and `locales/bn.json`. Reuse `common.*` for Save, Cancel, etc.
2. In the component:
   ```jsx
   import { useTranslation } from "react-i18next";
   const { t } = useTranslation();
   <h1>{t("assignments.title")}</h1>
   <p>{t("assignments.due", { date })}</p>   // "Due {{date}}"
   ```
3. A key missing in `bn.json` falls back to English, so you can translate step by step.

Only edit your own section of the JSON files (append-only, like other shared files).
