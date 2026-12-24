"""Copy orders from a paginated API into SQLite. Safe to run again and again.

    ORDERS_API_TOKEN=... python after.py https://api.example.com orders.db

Bad orders go to rejected.csv next to the database, with the reason.
"""

import csv
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path

MAX_ATTEMPTS = 5
MAX_WAIT_SECONDS = 60
TIMEOUT_SECONDS = 15


class SyncError(Exception):
    """The sync could not finish. Nothing was written."""


def fetch_page(base_url, token, page, sleep=time.sleep):
    """Get one page, retrying only the failures that can fix themselves."""
    request = urllib.request.Request(
        f"{base_url}/orders?page={page}", headers={"Authorization": f"Bearer {token}"})
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = 2 ** (attempt - 1)
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            problem = f"HTTP {error.code}"
            retry_after = error.headers.get("Retry-After", "")
            error.close()
            if error.code != 429 and error.code < 500:
                raise SyncError(f"page {page}: {problem}, not retrying") from error
            if retry_after.isdigit():
                wait = int(retry_after)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            problem = str(error)
        except json.JSONDecodeError as error:
            raise SyncError(f"page {page}: response was not valid JSON") from error
        if attempt < MAX_ATTEMPTS:
            sleep(min(wait, MAX_WAIT_SECONDS))
    raise SyncError(f"page {page}: gave up after {MAX_ATTEMPTS} attempts ({problem})")


def fetch_all(base_url, token, sleep=time.sleep):
    orders, page, seen = [], 1, set()
    while page is not None:
        if page in seen:
            raise SyncError(f"the API sent us back to page {page}")
        seen.add(page)
        data = fetch_page(base_url, token, page, sleep)
        orders.extend(data["orders"])
        page = data.get("next_page")
    return orders


def clean(order):
    """Return a row for the database, or raise ValueError with the reason."""
    for field in ("id", "email", "amount", "status"):
        if not order.get(field):
            raise ValueError(f"missing {field}")
    try:
        cents = Decimal(str(order["amount"])) * 100
    except InvalidOperation:
        raise ValueError(f"amount is not a number: {order['amount']!r}") from None
    if not cents.is_finite() or cents < 0 or cents != int(cents):
        raise ValueError(f"amount is not a valid price: {order['amount']!r}")
    return order["id"], order["email"], int(cents), order["status"]


def sync(base_url, db_path, token, sleep=time.sleep):
    """Fetch everything first, then write it in one transaction."""
    rows, rejected = {}, []
    for order in fetch_all(base_url, token, sleep):
        try:
            row = clean(order)
            rows[row[0]] = row  # a repeated order keeps its latest version
        except ValueError as reason:
            rejected.append((order.get("id", ""), str(reason)))

    db = sqlite3.connect(db_path)
    try:
        with db:  # commits on success, rolls back on any error
            db.execute("""CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, email TEXT NOT NULL,
                amount_cents INTEGER NOT NULL, status TEXT NOT NULL)""")
            db.executemany("""INSERT INTO orders VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET email = excluded.email,
                amount_cents = excluded.amount_cents, status = excluded.status""",
                           rows.values())
    finally:
        db.close()

    with open(Path(db_path).with_name("rejected.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([("id", "reason"), *rejected])
    return {"saved": len(rows), "rejected": len(rejected)}


def main():
    token = os.environ.get("ORDERS_API_TOKEN")
    if len(sys.argv) != 3 or not token:
        sys.exit("usage: ORDERS_API_TOKEN=... python after.py <api url> <database file>")
    try:
        result = sync(sys.argv[1].rstrip("/"), sys.argv[2], token)
    except SyncError as error:
        sys.exit(f"Sync failed, nothing was written: {error}")
    print(f"Saved {result['saved']} orders, rejected {result['rejected']} (see rejected.csv)")


if __name__ == "__main__":
    main()
