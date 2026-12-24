"""Reproduction harness for the NoteVault security review.

Launches the vulnerable app and then the hardened app, fires the same set of
requests at each, and prints PASS/FAIL for every finding:

  * against vulnerable_app/ a "PASS" means the exploit WORKED (vuln present)
  * against fixed_app/     a "PASS" means the exploit was BLOCKED (vuln fixed)

    python verify.py
"""

import http.client
import os
import socket
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))


def wait_for_port(port, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def req(port, method, path, body=None, cookie=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if body is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if cookie:
        headers["Cookie"] = cookie
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    text = resp.read().decode(errors="replace")
    setcookie = resp.getheader("Set-Cookie")
    conn.close()
    return resp.status, text, setcookie


def login(port, username, password):
    body = urllib.parse.urlencode({"username": username, "password": password})
    status, _, setcookie = req(port, "POST", "/login", body=body)
    cookie = setcookie.split(";")[0] if setcookie else None
    return status, cookie


def check(label, passed, detail=""):
    print(f"  [{'PASS' if passed else 'FAIL'}] {label}" + (f" - {detail}" if detail else ""))
    return passed


def run_vulnerable(port):
    print("\n== vulnerable_app (PASS = exploit succeeds) ==")
    ok = True

    status, cookie = login(port, "' OR '1'='1' -- ", "anything")
    ok &= check("SQLi auth bypass logs in without credentials",
                status == 302 and cookie is not None, f"status={status}")

    status, text, _ = req(port, "GET", "/note?id=2")
    ok &= check("IDOR: read another user's note with no login",
                "invoice" in text, "bob's private note returned")

    status, text, _ = req(port, "GET", "/note?" + urllib.parse.urlencode({"id": "0 OR 1=1"}))
    ok &= check("SQLi dumps every note at once", text.count("<b>") >= 3)

    payload = "<script>alert(1)</script>"
    status, text, _ = req(port, "GET", "/search?" + urllib.parse.urlencode({"q": payload}))
    ok &= check("Reflected XSS: script echoed unescaped", payload in text)

    status, text, _ = req(port, "GET", "/debug")
    ok &= check("Debug endpoint leaks the secret key", "SECRET_KEY=" in text)

    status, text, _ = req(port, "GET", "/admin/users")
    ok &= check("Admin page exposes password hashes with no auth",
                status == 200 and "admin" in text)
    return ok


def run_fixed(port):
    print("\n== fixed_app (PASS = exploit blocked) ==")
    ok = True

    status, cookie = login(port, "' OR '1'='1' -- ", "anything")
    ok &= check("SQLi auth bypass rejected", status != 302 and cookie is None, f"status={status}")

    status, alice = login(port, "alice", "password123")
    ok &= check("Legitimate login still works", status == 302 and alice is not None)

    status, text, _ = req(port, "GET", "/note?id=2", cookie=alice)
    ok &= check("IDOR blocked: alice cannot read bob's note", "invoice" not in text)

    status, text, _ = req(port, "GET", "/note?id=1", cookie=alice)
    ok &= check("Owner can still read their own note", "TLS cert" in text)

    status, text, _ = req(port, "GET", "/note?" + urllib.parse.urlencode({"id": "0 OR 1=1"}),
                          cookie=alice)
    ok &= check("SQLi input rejected as non-numeric", status == 400)

    payload = "<script>alert(1)</script>"
    status, text, _ = req(port, "GET", "/search?" + urllib.parse.urlencode({"q": payload}))
    ok &= check("XSS neutralised: script escaped", payload not in text and "&lt;script&gt;" in text)

    status, _, _ = req(port, "GET", "/debug")
    ok &= check("Debug endpoint removed", status == 404)

    status, text, _ = req(port, "GET", "/admin/users")
    ok &= check("Admin page requires admin role", status == 403)

    status, _, _ = req(port, "POST", "/import", body="anything")
    ok &= check("Insecure deserialization sink removed", status == 404)
    return ok


def serve(subdir, port, env_extra=None):
    env = dict(os.environ, **(env_extra or {}))
    proc = subprocess.Popen([sys.executable, "app.py"],
                            cwd=os.path.join(HERE, subdir), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_for_port(port):
        proc.terminate()
        raise SystemExit(f"{subdir} did not start on port {port}")
    return proc


def main():
    all_ok = True
    vuln = serve("vulnerable_app", 8070)
    try:
        all_ok &= run_vulnerable(8070)
    finally:
        vuln.terminate()

    fixed = serve("fixed_app", 8071, {"NOTEVAULT_SECRET": "test-secret-from-env"})
    try:
        all_ok &= run_fixed(8071)
    finally:
        fixed.terminate()

    print("\nRESULT:", "all checks passed" if all_ok else "some checks failed")
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
