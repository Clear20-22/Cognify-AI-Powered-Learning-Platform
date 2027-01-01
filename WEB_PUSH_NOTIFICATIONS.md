# Browser push notifications (N6 backend)

The backend exposes a VAPID public key at `GET /api/live/push/vapid-public-key`.
After the user grants browser permission, the PWA can send the browser's
`PushSubscription.toJSON()` result to the authenticated
`POST /api/live/push/subscriptions` endpoint. Use
`DELETE /api/live/push/subscriptions` with `{"endpoint":"..."}` to unregister
that browser. Only the authenticated user's subscription can be changed or
removed.

Configure `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY_PATH` (a securely mounted PEM
file), and `VAPID_SUBJECT` in the backend environment. Keep the private key out
of source control and logs. Generate or provision the matching VAPID key pair
outside the application; the private-key path must be readable by the backend.
Without complete VAPID settings, the key endpoint and subscription registration
return a clear 503 response.

Subscriptions are stored in MongoDB, limited to ten per account, and indexed by
user. Server-authorized notifications are delivered to active subscriptions
with bounded concurrency. Expired push endpoints are deleted automatically.
Push is best-effort: a push provider failure is logged without changing the
live notification or assignment response. Push payloads include only the
notification title, generic message, event name, and dashboard URL; grades,
feedback, and account data are never sent.

For SSRF protection, registration accepts HTTPS endpoints only from the browser
push services operated by Google, Mozilla, Microsoft, and Apple. The paired PWA
must use one of those browser push services.
