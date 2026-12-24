# Meridian API — Rate Limits

Rate limits are applied per API key and measured in requests per minute:

- Free: 60 requests/min
- Team: 600 requests/min
- Business: 3,000 requests/min
- Enterprise: custom, negotiated per contract

A short burst of up to 2x the limit is tolerated for 10 seconds before throttling begins.

When you exceed the limit the API returns HTTP status `429 Too Many Requests` with a `Retry-After` header telling you how many seconds to wait. Every response also includes `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and `X-RateLimit-Reset` headers so you can back off before being throttled.
