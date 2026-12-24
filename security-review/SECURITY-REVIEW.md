# Security review — NoteVault demo app

**Target:** `vulnerable_app/app.py` (NoteVault, a small note-keeping web app)
**Type:** white-box source review + dynamic verification on localhost
**Result:** 10 findings — 2 Critical, 5 High, 3 Medium. All fixed in `fixed_app/`.

> NoteVault is a practice target written to be reviewed. Every issue below is
> intentional. `python verify.py` exploits findings 1, 3, 4, 5, 8 and 9 against
> the vulnerable app and confirms they are blocked in the fixed app. For
> finding 2 it confirms only that the endpoint was removed. Findings 6, 7 and 10
> were identified and fixed by source review, without an automated check.

## Summary

| # | Finding | Severity | CWE | Status |
|---|---------|----------|-----|--------|
| 1 | SQL injection in login → authentication bypass | **Critical** | CWE-89 | Fixed |
| 2 | Insecure deserialization of request body (`/import`) → RCE | **Critical** | CWE-502 | Fixed |
| 3 | SQL injection in `/note` | High | CWE-89 | Fixed |
| 4 | Broken access control (IDOR) on `/note` | High | CWE-639 | Fixed |
| 5 | Missing authentication/authorization on `/admin/users` + hash disclosure | High | CWE-862 / CWE-200 | Fixed |
| 6 | Weak password storage (unsalted MD5) | High | CWE-916 | Fixed |
| 7 | Predictable, non-expiring session tokens | High | CWE-330 / CWE-384 | Fixed |
| 8 | Reflected XSS in `/search` | Medium | CWE-79 | Fixed |
| 9 | Sensitive data exposure via `/debug` and stack traces | Medium | CWE-215 / CWE-209 | Fixed |
| 10 | Hardcoded secret in source | Medium | CWE-798 | Fixed |

## Methodology

1. Read the source and mapped every route to its data flow (input → query →
   output), flagging each untrusted input that reaches a sink.
2. Confirmed findings 1, 3, 4, 5, 8 and 9 dynamically against a local instance
   (`verify.py`); the rest were confirmed by reading the source.
3. Wrote a fixed version and re-ran the same checks to confirm remediation
   without breaking legitimate behaviour (login, reading your own notes).

---

## Findings

### 1. SQL injection in login → authentication bypass — Critical (CWE-89)
**Where:** `vulnerable_app/app.py`, `do_POST` → `/login` (the `sql = ... f"...{user}..."` query).
**Issue:** The username and password hash are interpolated straight into the
SQL string. Submitting the username `' OR '1'='1' -- ` makes the `WHERE`
clause always true and comments out the password check, logging the attacker
in as the first user without any valid credential.
**Impact:** Full authentication bypass; an attacker becomes a valid user
(and, by picking the injection, any user).
**Evidence:** `verify.py` logs in with that username and no real password and
receives a `302` + session cookie.
**Fix (FIX #1):** Use a parameterized query — values are bound, never parsed as
SQL:
```python
DB.execute("SELECT username, password_hash, role FROM users WHERE username = ?", (user,))
```
Then verify the password in application code against the stored hash.

### 2. Insecure deserialization → remote code execution — Critical (CWE-502)
**Where:** `vulnerable_app/app.py`, `do_POST` → `/import` (`pickle.loads(raw)`).
**Issue:** The raw request body is deserialized with `pickle`, which executes
arbitrary code embedded in a crafted payload. Any client that can POST to
`/import` can run code on the server.
**Impact:** Remote code execution — the most severe outcome; full server
compromise.
**Fix (FIX #9):** Remove the pickle sink entirely. If structured import is
required, accept JSON and read only known fields into a known shape:
```python
data = json.loads(raw)            # data, not code
body = str(data["body"])[:10000]  # validate/whitelist every field
```
Never unpickle (or `yaml.load`, or `eval`) untrusted input.

### 3. SQL injection in `/note` — High (CWE-89)
**Where:** `do_GET` → `/note` (`f"... WHERE id = {note_id}"`).
**Issue:** The `id` query parameter is interpolated into SQL. `?id=0 OR 1=1`
returns every note; a `UNION SELECT` could read other tables (e.g. password
hashes).
**Impact:** Disclosure of all stored data.
**Evidence:** `verify.py` retrieves all three notes with a single injected id.
**Fix (FIX #1):** Parameterize and validate: reject non-numeric ids, then
`DB.execute("... WHERE id = ?", (int(raw_id),))`.

### 4. Broken access control / IDOR on `/note` — High (CWE-639)
**Where:** `do_GET` → `/note`.
**Issue:** `/note?id=N` returns note *N* with no check that it belongs to the
caller — and with no login at all. One user reads another's private note by
changing the id.
**Impact:** Confidentiality breach across tenants/users.
**Evidence:** `verify.py` reads bob's private invoice note with no session.
**Fix (FIX #4):** Require a session and scope the query to the owner, with an
explicit admin exception:
```python
DB.execute("SELECT owner, body FROM notes WHERE id = ? AND owner = ?", (id_, user))
```

### 5. Missing auth on `/admin/users` + hash disclosure — High (CWE-862 / CWE-200)
**Where:** `do_GET` → `/admin/users`.
**Issue:** The admin page needs no authentication and returns every user's
password hash and role.
**Impact:** Anonymous attacker enumerates all accounts and takes the hashes
offline to crack (made trivial by finding 6).
**Fix (FIX #6):** Require an authenticated admin (`role == "admin"`, else
`403`) and never include password hashes in any response.

### 6. Weak password storage — unsalted MD5 — High (CWE-916)
**Where:** `init_db` and `/login` (`hashlib.md5(pw...).hexdigest()`).
**Issue:** Passwords are hashed with a single round of MD5 and no salt. MD5 is
fast and broken; unsalted hashes fall instantly to rainbow tables and shared
hashes reveal shared passwords.
**Impact:** If the database leaks, essentially all passwords are recovered.
**Fix (FIX #3):** Use a slow, salted password hash. The fixed app uses
PBKDF2-HMAC-SHA256 with a per-user random salt and `hmac.compare_digest` for
constant-time verification. In production prefer argon2id or bcrypt.

### 7. Predictable, non-expiring session tokens — High (CWE-330 / CWE-384)
**Where:** `session_token()` (`md5(username)`).
**Issue:** The session cookie is just `md5(username)` — a fixed, guessable
value that never changes or expires. Knowing a username lets an attacker forge
that user's session. The cookie also lacks `HttpOnly`/`SameSite`.
**Impact:** Trivial session forgery and account takeover.
**Fix (FIX #2):** Issue a random token (`secrets.token_urlsafe(32)`) stored
server-side with an expiry, and set the cookie `HttpOnly; SameSite=Strict`.

### 8. Reflected XSS in `/search` — Medium (CWE-79)
**Where:** `do_GET` → `/search` (`f"...{q}..."`).
**Issue:** The `q` parameter is reflected into the HTML response without
encoding, so `?q=<script>...</script>` executes in the victim's browser via a
crafted link.
**Impact:** Session/cookie theft, actions as the victim, defacement.
**Evidence:** `verify.py` confirms the raw `<script>` tag is reflected.
**Fix (FIX #5):** HTML-escape all user data on output (`html.escape(q)`), and
add `Content-Security-Policy` and `X-Content-Type-Options: nosniff` as
defence-in-depth.

### 9. Sensitive data exposure via `/debug` and stack traces — Medium (CWE-215 / CWE-209)
**Where:** `/debug` and the `except` block that returns `traceback.format_exc()`.
**Issue:** `/debug` prints the secret key and config; unhandled errors return a
full Python traceback (file paths, code, library versions) to the client.
**Impact:** Leaks secrets and internal detail that accelerate other attacks.
**Fix (FIX #7):** Remove `/debug`; log errors server-side and return a generic
`500`; keep `DEBUG` off unless explicitly enabled by an operator.

### 10. Hardcoded secret in source — Medium (CWE-798)
**Where:** `SECRET_KEY = "..."` at module top.
**Issue:** A secret committed to source control is visible to anyone with repo
access and is identical across every environment.
**Impact:** Compromise of anything the secret protects; it cannot be rotated
without a code change.
**Fix (FIX #8):** Read secrets from the environment (or a secrets manager) and
refuse to start if unset — never commit them.

---

## Notes for production

The fixed app closes the findings above but is still a demo. A production
service would also need: HTTPS/TLS everywhere; CSRF protection on state-changing
requests; a vetted web framework and session store rather than hand-rolled
handlers; centralized auth with lockout/MFA; structured security logging and
alerting; dependency and secret scanning in CI; and input size/time limits at a
reverse proxy. These are out of scope for this review of the application code.
