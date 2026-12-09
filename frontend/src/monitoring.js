// S2 (W24): optional Sentry error monitoring. Does nothing unless VITE_SENTRY_DSN is set.
import * as Sentry from "@sentry/react";

const dsn = import.meta.env.VITE_SENTRY_DSN;

export const monitoringEnabled = Boolean(dsn);

if (monitoringEnabled) {
  Sentry.init({
    dsn,
    environment: import.meta.env.VITE_SENTRY_ENVIRONMENT || import.meta.env.MODE,
    sendDefaultPii: false, // never attach IPs/emails automatically
    tracesSampleRate: 0,
  });
}

// React 19 root error hooks: report render errors to Sentry when it is enabled.
export const reactErrorHandlers = monitoringEnabled
  ? {
      onUncaughtError: Sentry.reactErrorHandler(),
      onCaughtError: Sentry.reactErrorHandler(),
      onRecoverableError: Sentry.reactErrorHandler(),
    }
  : {};
