import { useEffect, useRef, useState } from "react";

const secondsUntil = (iso, offset) =>
  Math.max(0, Math.ceil((new Date(iso).getTime() - (Date.now() + offset)) / 1000));

// Countdown to `expiresAt` for a timed quiz (FR-QZ-04).
// `serverTime` (from the same response) corrects for a wrong clock on the student's device.
// Calls `onExpire` once when the time runs out. Returns the whole seconds left (null without expiresAt).
export function useQuizTimer(expiresAt, serverTime, onExpire) {
  const [offset] = useState(() => (serverTime ? new Date(serverTime).getTime() - Date.now() : 0));
  const onExpireRef = useRef(onExpire);
  const [secondsLeft, setSecondsLeft] = useState(() =>
    expiresAt ? secondsUntil(expiresAt, offset) : null
  );

  useEffect(() => {
    onExpireRef.current = onExpire;
  }, [onExpire]);

  useEffect(() => {
    if (!expiresAt) return undefined;
    let fired = false;
    const tick = () => {
      const left = secondsUntil(expiresAt, offset);
      setSecondsLeft(left);
      if (left <= 0 && !fired) {
        fired = true;
        onExpireRef.current?.();
      }
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, [expiresAt, offset]);

  return secondsLeft;
}

export const formatCountdown = (seconds) => {
  if (seconds == null) return "--:--";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  const mm = String(m).padStart(h ? 2 : 1, "0");
  const ss = String(s).padStart(2, "0");
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
};
