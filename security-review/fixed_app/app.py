"""
============================================================================
 NoteVault - HARDENED version. The fixes for every finding in the review.
============================================================================
Same behaviour as ../vulnerable_app/app.py, with each vulnerability remediated.
Fix references appear as `# FIX #n:` comments matching ../SECURITY-REVIEW.md.

    python app.py      # serves http://127.0.0.1:8071

Standard library only. This is still a demo, not production-grade; see the
"Notes for production" section of the review.
"""

import hashlib
import hmac
import html
import http.server
import os
import secrets
import sqlite3
import time
import urllib.parse

# FIX #8: no secret in source. Read from the environment; refuse to start
# without it so a missing value can't silently fall back to a known default.
SECRET_KEY = os.environ.get("NOTEVAULT_SECRET")
# FIX #7: debug responses off by default; opt in only via the environment.
DEBUG = os.environ.get("NOTEVAULT_DEBUG") == "1"

# FIX #3: password hashing parameters (PBKDF2-HMAC-SHA256 with a per-user
# random salt). Prefer argon2id/bcrypt in production; PBKDF2 is used here to
# stay within the standard library.
PBKDF2_ROUNDS = 240_000

DB = sqlite3.connect(":memory:", check_same_thread=False)

# FIX #2: sessions are random, server-side, and expire.
SESSIONS = {}  # token -> {"user": str, "expires": float}
SESSION_TTL = 30 * 60  # seconds

# FIX #10: simple failed-login throttling.
LOGIN_FAILS = {}  # username -> [timestamps]
MAX_FAILS, LOCKOUT_WINDOW = 5, 15 * 60


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ROUNDS)
    return salt.hex() + "$" + digest.hex()


def verify_password(password, stored):
    salt_hex, _ = stored.split("$", 1)
    # FIX #3: constant-time comparison to avoid timing side channels.
    return hmac.compare_digest(hash_password(password, bytes.fromhex(salt_hex)), stored)


def init_db():
    c = DB.cursor()
    c.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, role TEXT);
        CREATE TABLE notes (id INTEGER PRIMARY KEY, owner TEXT, body TEXT);
        """
    )
    for name, pw, role in [("alice", "password123", "user"),
                           ("bob", "hunter2", "user"),
                           ("admin", "admin", "admin")]:
        c.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                  (name, hash_password(pw), role))
    c.executemany("INSERT INTO notes (owner, body) VALUES (?, ?)", [
        ("alice", "Alice: renew the TLS cert before March."),
        ("bob", "Bob: pay supplier invoice #4471, bank ****8812."),
        ("admin", "Admin: root password rotation scheduled Friday."),
    ])
    DB.commit()


def current_user(handler):
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        p = part.strip()
        if p.startswith("session="):
            sess = SESSIONS.get(p[len("session="):])
            if sess and sess["expires"] > time.time():
                return sess["user"], sess["role"]
    return None, None


def locked_out(username):
    now = time.time()
    fails = [t for t in LOGIN_FAILS.get(username, []) if now - t < LOCKOUT_WINDOW]
    LOGIN_FAILS[username] = fails
    return len(fails) >= MAX_FAILS


PAGE = """<!doctype html><title>NoteVault</title>
<h1>NoteVault</h1>
<form method=post action=/login>
  user <input name=username> pass <input name=password type=password>
  <button>log in</button>
</form>
<p>Logged in as: <b>{user}</b></p>
<ul>
  <li><a href="/note?id=1">view note 1</a></li>
  <li><a href="/search?q=hello">search</a></li>
  <li><a href="/admin/users">admin: users</a></li>
</ul>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, body, status=200, ctype="text/html", headers=None):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        # FIX #5: defence-in-depth headers against XSS and clickjacking.
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (headers or {}):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            url = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(url.query)
            user, role = current_user(self)
            if url.path == "/":
                self._send(PAGE.format(user=html.escape(user or "(anonymous)")))
            elif url.path == "/search":
                q = params.get("q", [""])[0]
                # FIX #5: escape user input before putting it in HTML.
                self._send(f"<h1>Search</h1><p>You searched for: {html.escape(q)}</p>")
            elif url.path == "/note":
                if not user:
                    return self._send("<p>login required</p>", status=401)
                raw_id = params.get("id", ["0"])[0]
                if not raw_id.isdigit():
                    return self._send("<p>bad id</p>", status=400)
                # FIX #1: parameterized query (no string building).
                # FIX #4: scope the row to the caller, unless they are admin.
                if role == "admin":
                    rows = DB.execute("SELECT owner, body FROM notes WHERE id = ?",
                                      (int(raw_id),)).fetchall()
                else:
                    rows = DB.execute(
                        "SELECT owner, body FROM notes WHERE id = ? AND owner = ?",
                        (int(raw_id), user)).fetchall()
                out = "".join(f"<p><b>{html.escape(o)}</b>: {html.escape(b)}</p>"
                              for o, b in rows)
                self._send(f"<h1>Note</h1>{out or '<p>not found</p>'}")
            elif url.path == "/admin/users":
                # FIX #6: require an authenticated admin; never expose hashes.
                if role != "admin":
                    return self._send("<p>forbidden</p>", status=403)
                rows = DB.execute("SELECT username, role FROM users").fetchall()
                out = "".join(f"<tr><td>{html.escape(u)}</td><td>{html.escape(r)}</td></tr>"
                              for u, r in rows)
                self._send(f"<h1>Users</h1><table border=1>{out}</table>")
            else:
                self._send("<h1>404</h1>", status=404)
        except Exception:
            # FIX #7: never leak internals; log server-side, return a generic page.
            import logging
            logging.exception("unhandled error")
            self._send("<h1>500</h1><p>Something went wrong.</p>", status=500)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length)
        url = urllib.parse.urlparse(self.path)
        if url.path == "/login":
            form = urllib.parse.parse_qs(raw.decode())
            user = form.get("username", [""])[0]
            pw = form.get("password", [""])[0]
            if locked_out(user):
                return self._send("<p>too many attempts; try later</p>", status=429)
            # FIX #1: parameterized query.
            rows = DB.execute("SELECT username, password_hash, role FROM users WHERE username = ?",
                              (user,)).fetchall()
            if rows and verify_password(pw, rows[0][1]):
                token = secrets.token_urlsafe(32)  # FIX #2
                SESSIONS[token] = {"user": rows[0][0], "role": rows[0][2],
                                   "expires": time.time() + SESSION_TTL}
                self.send_response(302)
                # FIX #2: HttpOnly + SameSite so script can't read the cookie
                # and it isn't sent cross-site.
                self.send_header("Set-Cookie",
                                 f"session={token}; HttpOnly; SameSite=Strict; Path=/")
                self.send_header("Location", "/")
                self.end_headers()
            else:
                LOGIN_FAILS.setdefault(user, []).append(time.time())
                self._send("<p>login failed</p>", status=401)
        else:
            # FIX #9: the pickle/import sink is removed entirely. If structured
            # import is needed, parse JSON into known fields - never unpickle
            # untrusted input.
            self._send("<h1>404</h1>", status=404)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not SECRET_KEY:
        raise SystemExit("Refusing to start: set NOTEVAULT_SECRET in the environment.")
    init_db()
    print("NoteVault (hardened) on http://127.0.0.1:8071  - Ctrl+C to stop")
    http.server.HTTPServer(("127.0.0.1", 8071), Handler).serve_forever()
