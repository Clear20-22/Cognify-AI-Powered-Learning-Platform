import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";
import { useTour, goToStep, endTour } from "../onboarding/tourStore";
import "../onboarding/tour.css";

// First-run product tour (M4, W20) on the real pages.
// Each step opens its page, dims everything else and spotlights the real button
// (found by its data-tour attribute) with a pulsing ring and a callout card.
// `targets` are tried in order; if none is visible, the card is centred.
const STEPS = {
  student: [
    { key: "welcome", route: "/dashboard", targets: [] },
    { key: "documents", route: "/documents", targets: ["nav-documents"] },
    { key: "practice", route: "/practicetest", targets: ["practice-create", "nav-practicetest"] },
    { key: "performance", route: "/performance", targets: ["performance-weak", "nav-performance"] },
    // ChatPage has no Sidebar (the tour lives there), so point at Chat from the Dashboard.
    { key: "chat", route: "/dashboard", targets: ["nav-chat"] },
    { key: "classrooms", route: "/classrooms", targets: ["classrooms-actions", "nav-classrooms"] },
    { key: "language", route: "/dashboard", targets: ["language-switch"] },
    { key: "settings", route: "/settings", targets: ["nav-settings"] },
  ],
  teacher: [
    { key: "welcomeTeacher", route: "/dashboard", targets: [] },
    { key: "courses", route: "/courses", targets: ["nav-courses"] },
    { key: "quizzes", route: "/quizzes", targets: ["quizzes-new", "nav-quizzes"] },
    { key: "teacherDashboard", route: "/teacher", targets: ["nav-teacher"] },
    { key: "classroomsTeacher", route: "/classrooms", targets: ["classrooms-actions", "nav-classrooms"] },
    { key: "language", route: "/dashboard", targets: ["language-switch"] },
    { key: "settings", route: "/settings", targets: ["nav-settings"] },
  ],
};

const PAD = 8; // space between the element and the spotlight edge
const CARD_W = 320;
const GAP = 16;

function findTarget(targets) {
  for (const name of targets) {
    const el = document.querySelector(`[data-tour="${name}"]`);
    if (!el) continue;
    const r = el.getBoundingClientRect();
    const visible =
      r.width > 0 && r.height > 0 && r.right > 0 && r.left < window.innerWidth;
    if (visible) return el;
  }
  return null;
}

// Place the card right of the spotlight, else below, else above; keep it on screen.
function placeCard(rect, cardH) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const clampX = (x) => Math.min(Math.max(x, 12), vw - CARD_W - 12);
  const clampY = (y) => Math.min(Math.max(y, 12), vh - cardH - 12);
  if (!rect) return { left: (vw - CARD_W) / 2, top: (vh - cardH) / 2, side: "none" };
  if (rect.right + GAP + CARD_W < vw - 12) {
    return { left: rect.right + GAP, top: clampY(rect.top + rect.height / 2 - cardH / 2), side: "left" };
  }
  if (rect.bottom + GAP + cardH < vh - 12) {
    return { left: clampX(rect.left + rect.width / 2 - CARD_W / 2), top: rect.bottom + GAP, side: "top" };
  }
  return { left: clampX(rect.left + rect.width / 2 - CARD_W / 2), top: clampY(rect.top - GAP - cardH), side: "bottom" };
}

function OnboardingTour() {
  const { t } = useTranslation();
  const { hasRole, isDemo } = useAuth();
  const { active, step } = useTour();
  const navigate = useNavigate();
  const location = useLocation();
  const cardRef = useRef(null);
  const [rect, setRect] = useState(null);
  const [cardH, setCardH] = useState(200);

  const steps = hasRole("teacher", "admin") ? STEPS.teacher : STEPS.student;
  const current = active ? steps[Math.min(step, steps.length - 1)] : null;
  const last = step >= steps.length - 1;

  // Open the step's page.
  useEffect(() => {
    if (current && location.pathname !== current.route) navigate(current.route);
  }, [current, location.pathname, navigate]);

  // Follow the target element every frame: it may load late, scroll or animate.
  useEffect(() => {
    if (!current) return undefined;
    let raf;
    let scrolled = false;
    const tick = () => {
      const el = findTarget(current.targets);
      if (el) {
        if (!scrolled) {
          el.scrollIntoView({ block: "center", behavior: "smooth" });
          scrolled = true;
        }
        const r = el.getBoundingClientRect();
        setRect((prev) =>
          prev &&
          Math.abs(prev.top - r.top) < 0.5 &&
          Math.abs(prev.left - r.left) < 0.5 &&
          Math.abs(prev.width - r.width) < 0.5 &&
          Math.abs(prev.height - r.height) < 0.5
            ? prev
            : { top: r.top, left: r.left, width: r.width, height: r.height, right: r.right, bottom: r.bottom }
        );
      } else {
        setRect(null);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [current]);

  // Measure the card after each step / language change to place it correctly.
  useLayoutEffect(() => {
    if (cardRef.current) setCardH(cardRef.current.offsetHeight);
  }, [active, step, t]);

  useEffect(() => {
    if (!active) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") endTour();
      if (e.key === "ArrowRight") (last ? endTour() : goToStep(step + 1));
      if (e.key === "ArrowLeft" && step > 0) goToStep(step - 1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, step, last]);

  useEffect(() => {
    if (active) cardRef.current?.focus();
  }, [active, step]);

  if (!current || isDemo) return null;

  const spot = rect && {
    top: rect.top - PAD,
    left: rect.left - PAD,
    width: rect.width + PAD * 2,
    height: rect.height + PAD * 2,
  };
  const card = placeCard(
    spot && { ...spot, right: spot.left + spot.width, bottom: spot.top + spot.height },
    cardH
  );
  const move = "transition-all duration-500 ease-in-out";

  return (
    <div className="fixed inset-0 z-[80]" aria-live="polite">
      {/* Dim layer with a hole: the spotlight's huge shadow darkens everything else */}
      {spot ? (
        <>
          <div
            className={`fixed rounded-xl pointer-events-none ${move}`}
            style={{ ...spot, boxShadow: "0 0 0 9999px rgba(17, 24, 39, 0.6)" }}
          />
          {/* Pulsing ring that marks the element */}
          <div
            className={`fixed rounded-xl border-2 border-red-500 pointer-events-none ${move}`}
            style={spot}
          >
            <span className="absolute inset-0 rounded-xl border-2 border-red-400 animate-ping" />
          </div>
        </>
      ) : (
        <div className="fixed inset-0 bg-gray-900/60 transition-opacity duration-500" />
      )}

      {/* Callout card */}
      <div
        ref={cardRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="tour-title"
        className={`fixed rounded-xl bg-white shadow-2xl focus:outline-none ${move}`}
        style={{ top: card.top, left: card.left, width: CARD_W }}
      >
        {card.side !== "none" && (
          <span
            aria-hidden="true"
            className={`absolute w-3 h-3 bg-white rotate-45 ${
              card.side === "left"
                ? "-left-1.5 top-1/2 -translate-y-1/2"
                : card.side === "top"
                ? "-top-1.5 left-1/2 -translate-x-1/2"
                : "-bottom-1.5 left-1/2 -translate-x-1/2"
            }`}
          />
        )}
        <div key={step} className="tour-step-in p-5">
          <p className="text-xs font-medium text-red-600 mb-1">
            {t("onboarding.stepOf", { step: step + 1, total: steps.length })}
          </p>
          <h2 id="tour-title" className="text-base font-semibold text-gray-900">
            {t(`onboarding.steps.${current.key}.title`)}
          </h2>
          <p className="mt-1.5 text-sm text-gray-600 leading-relaxed">
            {t(`onboarding.steps.${current.key}.text`)}
          </p>
        </div>
        <div className="flex items-center justify-between border-t border-gray-100 px-5 py-3">
          <div className="flex gap-1" aria-hidden="true">
            {steps.map((s, i) => (
              <span
                key={s.key + i}
                className={`h-1.5 rounded-full transition-all duration-300 ${
                  i === step ? "w-4 bg-red-600" : "w-1.5 bg-gray-300"
                }`}
              />
            ))}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={endTour}
              className="text-xs text-gray-500 hover:text-gray-700 px-1"
            >
              {t("onboarding.skip")}
            </button>
            {step > 0 && (
              <button
                type="button"
                onClick={() => goToStep(step - 1)}
                className="text-sm font-medium border border-gray-300 rounded-md px-3 py-1 text-gray-800 hover:bg-gray-50"
              >
                {t("common.back")}
              </button>
            )}
            <button
              type="button"
              onClick={() => (last ? endTour() : goToStep(step + 1))}
              className="text-sm font-medium rounded-md px-3 py-1 bg-red-600 text-white hover:bg-red-700"
            >
              {last ? t("onboarding.finish") : t("onboarding.next")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default OnboardingTour;
