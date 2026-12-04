import React from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { SparklesIcon } from "@heroicons/react/24/outline";

// Pages where the floating "Go Pro" button is not shown.
const HIDDEN_ON = ["/", "/pro"];

// Floating "Go Pro" button shown at the bottom right of every signed-in page.
// Clicking it opens the Pro plan page.
function FloatingProButton() {
  const navigate = useNavigate();
  const { pathname } = useLocation();

  // Also hidden on chat pages: it would cover the Send button at the bottom right.
  if (HIDDEN_ON.includes(pathname) || pathname === "/chat" || pathname.startsWith("/chat/")) return null;

  return (
    <button
      type="button"
      onClick={() => navigate("/pro")}
      aria-label="See the Pro plan"
      className="group fixed bottom-6 right-6 sm:bottom-8 sm:right-8 z-50 w-14 h-14 rounded-full bg-gradient-to-br from-red-500 to-red-700 text-white shadow-lg shadow-red-600/40 flex items-center justify-center transition-all duration-300 hover:scale-110 hover:shadow-xl hover:shadow-red-600/50 focus:outline-none focus-visible:ring-4 focus-visible:ring-red-300"
    >
      {/* Soft pulsing halo */}
      <span className="absolute inset-0 rounded-full bg-red-500 opacity-40 animate-ping motion-reduce:hidden" />
      <SparklesIcon className="relative w-7 h-7 transition-transform duration-300 group-hover:rotate-12" />
      {/* Small "PRO" tag */}
      <span className="absolute -top-1 -right-1 rounded-full bg-yellow-400 px-1.5 py-0.5 text-[10px] font-extrabold leading-none text-gray-900 shadow">
        PRO
      </span>
      {/* Hover label that slides out to the left of the button */}
      <span
        role="tooltip"
        className="pointer-events-none absolute right-full mr-3 top-1/2 -translate-y-1/2 whitespace-nowrap rounded-full bg-gray-900 px-4 py-2 text-sm font-medium text-white shadow-lg opacity-0 translate-x-2 transition-all duration-300 group-hover:opacity-100 group-hover:translate-x-0 group-focus-visible:opacity-100 group-focus-visible:translate-x-0"
      >
        Unlock Cognify Pro ✨
      </span>
    </button>
  );
}

export default FloatingProButton;
