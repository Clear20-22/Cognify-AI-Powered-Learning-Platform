import React, { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { SparklesIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { markOnboardingSeen } from "../settings/preferences";
import { useUserId } from "../hooks/useAuth.jsx";
import "../onboarding/tour.css";
import {
  startTour,
  remindTourLater,
  shouldShowTourPrompt,
  useTour,
} from "../onboarding/tourStore";

// Popup that tells users about the start tour (M4). It points at Settings in the
// sidebar, where the tour can always be replayed.
//   Start tour      -> runs the tour now (finishing or skipping it = seen)
//   Already seen    -> never shown again
//   Remind me later -> hidden until the next login
const CARD_W = 300;

function settingsRect() {
  const el = document.querySelector('[data-tour="nav-settings"]');
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.right > 0 && r.left < window.innerWidth ? r : null;
}

function TourPrompt() {
  const { t } = useTranslation();
  const { active } = useTour();
  const userId = useUserId();
  const [open, setOpen] = useState(() => shouldShowTourPrompt(userId));
  const [anchor, setAnchor] = useState(null);

  // Keep pointing at the Settings item as the sidebar opens, closes or resizes.
  useEffect(() => {
    if (!open) return undefined;
    let raf;
    const tick = () => {
      const r = settingsRect();
      setAnchor((prev) =>
        r && prev && Math.abs(prev.top - r.top) < 0.5 && Math.abs(prev.right - r.right) < 0.5
          ? prev
          : r && { top: r.top, right: r.right, height: r.height }
      );
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [open]);

  if (!open || active) return null;

  const close = (action) => {
    if (action === "seen") markOnboardingSeen(userId);
    if (action === "later") remindTourLater(userId);
    if (action === "start") startTour(userId);
    setOpen(false);
  };

  // Beside the Settings item when it is visible, otherwise bottom-right.
  const style = anchor
    ? {
        left: anchor.right + 14,
        top: Math.min(
          Math.max(anchor.top + anchor.height / 2 - 80, 12),
          window.innerHeight - 200
        ),
        width: CARD_W,
      }
    : { right: 16, bottom: 16, width: CARD_W };

  return (
    <div
      role="dialog"
      aria-labelledby="tour-prompt-title"
      className="tour-prompt-in fixed z-[75] rounded-xl bg-white shadow-2xl border border-gray-200"
      style={style}
    >
      {anchor && (
        <span
          aria-hidden="true"
          className="absolute -left-1.5 w-3 h-3 bg-white border-l border-b border-gray-200 rotate-45"
          style={{ top: anchor.top + anchor.height / 2 - style.top - 6 }}
        />
      )}
      <button
        type="button"
        onClick={() => close("later")}
        className="absolute top-2 right-2 p-1 rounded-md text-gray-400 hover:bg-gray-100 hover:text-gray-600"
        aria-label={t("tourPrompt.later")}
      >
        <XMarkIcon className="w-4 h-4" />
      </button>
      <div className="p-4 pr-8 flex gap-3">
        <div className="w-9 h-9 rounded-full bg-red-50 text-red-600 flex items-center justify-center flex-shrink-0">
          <SparklesIcon className="w-5 h-5" aria-hidden="true" />
        </div>
        <div>
          <h2 id="tour-prompt-title" className="text-sm font-semibold text-gray-900">
            {t("tourPrompt.title")}
          </h2>
          <p className="mt-1 text-xs text-gray-600 leading-relaxed">{t("tourPrompt.text")}</p>
        </div>
      </div>
      <div className="px-4 pb-4 flex flex-col gap-2">
        <button
          type="button"
          onClick={() => close("start")}
          className="w-full text-sm font-medium rounded-md px-3 py-1.5 bg-red-600 text-white hover:bg-red-700"
        >
          {t("tourPrompt.start")}
        </button>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => close("seen")}
            className="flex-1 text-xs font-medium border border-gray-300 rounded-md px-2 py-1.5 text-gray-700 hover:bg-gray-50"
          >
            {t("tourPrompt.seen")}
          </button>
          <button
            type="button"
            onClick={() => close("later")}
            className="flex-1 text-xs font-medium border border-gray-300 rounded-md px-2 py-1.5 text-gray-700 hover:bg-gray-50"
          >
            {t("tourPrompt.later")}
          </button>
        </div>
      </div>
    </div>
  );
}

export default TourPrompt;
