# Security review — vulnerable web app + remediation

A white-box security review of a small web app. It shows the full loop a client
pays for: find the flaws, prove they're real, fix them, prove the fix.

- **[SECURITY-REVIEW.md](SECURITY-REVIEW.md)** — the deliverable: 10 findings
  (2 Critical, 5 High, 3 Medium) with severity, CWE, location, impact, and the
  fix for each.
- **`vulnerable_app/app.py`** — the intentionally vulnerable target. **Do not
  deploy.** Run only on localhost.
- **`fixed_app/app.py`** — the hardened version; each `# FIX #n:` comment maps
  to a finding.
- **`verify.py`** — reproduction harness. It exploits six of the findings
  (1, 3, 4, 5, 8, 9) against the vulnerable app, then confirms the hardened app
  blocks them. For finding 2 it only confirms the vulnerable endpoint is gone.
  Findings 6, 7 and 10 come from source review and have no automated check.

## Run it

Tested on **Python 3.12** (standard library only — nothing to install).

```bash
python verify.py          # exploit vulnerable, confirm fixed  (15 checks)
```

Or run an app and poke at it in a browser:

```bash
python vulnerable_app/app.py                       # http://127.0.0.1:8070
NOTEVAULT_SECRET=dev python fixed_app/app.py        # http://127.0.0.1:8071
```

Expected `verify.py` output: every check PASS — meaning each tested exploit
works on the vulnerable app and is blocked on the fixed one.

## Scope and ethics

This target is self-contained and runs locally; the review is of code you own.
Real engagements are only ever run against systems you have written
authorization to test.
