"""
============================================================================
 NoteVault - INTENTIONALLY VULNERABLE practice application.  DO NOT DEPLOY.
============================================================================
This is a training target for a security review. Every security flaw in here
is deliberate and documented in ../SECURITY-REVIEW.md, with a fixed version in
../fixed_app/. Run it only on your own machine (localhost), never on a public
or shared host.

    python app.py      # serves http://127.0.0.1:8070

Standard library only; no packages to install.
"""

import hashlib
import http.server
import pickle
import sqlite3
import traceback
import urllib.parse

# --- VULN: hardcoded secret committed to source control (CWE-798) ----------
SECRET_KEY = "s3cr3t-signing-key-do-not-change"
DEBUG = True  # --- VULN: debug responses enabled (CWE-489/CWE-209) ---------

DB = sqlite3.connect(":memory:", check_same_thread=False)


def init_db():
    c = DB.cursor()
    c.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_md5 TEXT, role TEXT);
        CREATE TABLE notes (id INTEGER PRIMARY KEY, owner TEXT, body TEXT);
        """
    )
    # --- VULN: passwords stored as unsalted MD5 (CWE-916) ------------------
    users = [
        ("alice", "password123", "user"),
        ("bob", "hunter2", "user"),
        ("admin", "admin", "admin"),
    ]
    for name, pw, role in users:
        c.execute(
            "INSERT INTO users (username, password_md5, role) VALUES (?, ?, ?)",
            (name, hashlib.md5(pw.encode()).hexdigest(), role),
        )
    notes = [
        ("alice", "Alice: renew the TLS cert before March."),
        ("bob", "Bob: pay supplier invoice #4471, bank ****8812."),
        ("admin", "Admin: root password rotation scheduled Friday."),
    ]
    c.executemany("INSERT INTO notes (owner, body) VALUES (?, ?)", notes)
    DB.commit()


def session_token(username):
    # --- VULN: token is a predictable hash of the username, not signed,
    #           not random, never expires (CWE-330/CWE-384/CWE-547) ---------
    return hashlib.md5(username.encode()).hexdigest()


def current_user(handler):
    cookie = handler.headers.get("Cookie", "")
    for part in cookie.split(";"):
        if part.strip().startswith("session="):
            token = part.strip()[len("session="):]
            for (name,) in DB.execute("SELECT username FROM users"):
                if session_token(name) == token:
                    return name
    return None


PAGE = """<!doctype html><title>NoteVault (vulnerable)</title>
<h1>NoteVault</h1>
<p><b>Intentionally vulnerable demo - do not deploy.</b></p>
<form method=post action=/login>
  user <input name=username> pass <input name=password type=password>
  <button>log in</button>
</form>
<p>Logged in as: <b>{user}</b></p>
<ul>
  <li><a href="/note?id=1">view note 1</a> (try other ids)</li>
  <li><a href="/search?q=hello">search</a></li>
  <li><a href="/admin/users">admin: users</a></li>
  <li><a href="/debug">debug</a></li>
</ul>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, body, status=200, ctype="text/html"):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            url = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(url.query)
            if url.path == "/":
                self._send(PAGE.format(user=current_user(self) or "(anonymous)"))
            elif url.path == "/search":
                q = params.get("q", [""])[0]
                # --- VULN: reflected XSS, user input echoed unescaped (CWE-79)
                self._send(f"<h1>Search</h1><p>You searched for: {q}</p>")
            elif url.path == "/note":
                note_id = params.get("id", ["0"])[0]
                # --- VULN: SQL injection via string interpolation (CWE-89)
                #     AND no check that the note belongs to the caller (IDOR,
                #     CWE-639/CWE-862) ---------------------------------------
                sql = f"SELECT owner, body FROM notes WHERE id = {note_id}"
                rows = DB.execute(sql).fetchall()
                out = "".join(f"<p><b>{o}</b>: {b}</p>" for o, b in rows)
                self._send(f"<h1>Note</h1>{out or '<p>not found</p>'}")
            elif url.path == "/admin/users":
                # --- VULN: no authentication / authorization on an admin
                #     page; also dumps password hashes (CWE-862/CWE-200) -----
                rows = DB.execute("SELECT username, password_md5, role FROM users").fetchall()
                out = "".join(f"<tr><td>{u}</td><td>{h}</td><td>{r}</td></tr>" for u, h, r in rows)
                self._send(f"<h1>Users</h1><table border=1>{out}</table>")
            elif url.path == "/debug":
                # --- VULN: leaks secrets and internal config (CWE-215) ------
                self._send(f"<h1>debug</h1><pre>SECRET_KEY={SECRET_KEY}\nDEBUG={DEBUG}</pre>")
            else:
                self._send("<h1>404</h1>", status=404)
        except Exception:
            # --- VULN: stack traces returned to the client (CWE-209) --------
            self._send(f"<pre>{traceback.format_exc()}</pre>", status=500)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        url = urllib.parse.urlparse(self.path)
        if url.path == "/login":
            form = urllib.parse.parse_qs(raw.decode())
            user = form.get("username", [""])[0]
            pw = form.get("password", [""])[0]
            pw_md5 = hashlib.md5(pw.encode()).hexdigest()
            # --- VULN: SQL injection in the login query (CWE-89); classic
            #     auth bypass with  username = ' OR '1'='1' --  ---------------
            sql = (
                "SELECT username FROM users "
                f"WHERE username = '{user}' AND password_md5 = '{pw_md5}'"
            )
            rows = DB.execute(sql).fetchall()
            if rows:
                name = rows[0][0]
                self.send_response(302)
                self.send_header("Set-Cookie", f"session={session_token(name)}")
                self.send_header("Location", "/")
                self.end_headers()
            else:
                self._send("<p>login failed</p>", status=401)
        elif url.path == "/import":
            # --- VULN: insecure deserialization of untrusted input -> RCE
            #     (CWE-502). Never unpickle data from a request. -------------
            obj = pickle.loads(raw)
            self._send(f"<pre>imported: {obj!r}</pre>")
        else:
            self._send("<h1>404</h1>", status=404)

    def log_message(self, *args):
        pass  # quiet


if __name__ == "__main__":
    init_db()
    print("NoteVault (VULNERABLE) on http://127.0.0.1:8070  - Ctrl+C to stop")
    http.server.HTTPServer(("127.0.0.1", 8070), Handler).serve_forever()
