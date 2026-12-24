# Meridian API — Authentication

The Meridian API base URL is `https://api.meridian.example/v1`.

There are two ways to authenticate:

1. **API keys** — for personal scripts and server-to-server use. Create a key under Settings → Developer. The key is shown only once at creation, so store it immediately. Send it on every request in the `Authorization: Bearer <key>` header. Keys can be created as read-only.
2. **OAuth 2.0** — for third-party applications acting on behalf of a user. Register your application to receive a `client_id` and `client_secret`, then use the authorization-code flow. Available scopes are `read`, `write`, and `admin`.

You can rotate an API key at any time. After rotation, the previous key keeps working for a 24-hour grace period so you can update your systems without downtime.
