import React from "react";

/** Small red count bubble, e.g. <UnreadBadge count={3} />. Renders nothing at 0. */
function UnreadBadge({ count, className = "" }) {
  if (!count) return null;
  return (
    <span
      className={`inline-flex min-w-[1.25rem] h-5 px-1.5 items-center justify-center rounded-full bg-red-600 text-white text-[11px] font-bold leading-none shadow ring-2 ring-white ${className}`}
      aria-label={`${count} unread`}
    >
      {count > 99 ? "99+" : count}
    </span>
  );
}

export default UnreadBadge;
