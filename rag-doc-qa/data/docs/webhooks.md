# Meridian — Webhooks

Configure webhooks under Settings → Integrations. Meridian can notify your endpoint about these events: `task.created`, `task.updated`, `task.completed`, `project.archived`, and `comment.added`.

Each payload is signed so you can verify it came from Meridian. The signature is an **HMAC-SHA256** of the request body using your webhook signing secret, sent in the `X-Meridian-Signature` header. Recompute the HMAC on your side and compare before trusting a payload.

Your endpoint must return a `2xx` status within **10 seconds**. If delivery fails, Meridian retries up to **5 times** with exponential backoff over roughly one hour before giving up.
