"""The broken script, written for this exercise. See README.md for what's wrong."""

import json
import sqlite3
import urllib.request

TOKEN = "demo-token"


def sync(base_url, db_path):
    db = sqlite3.connect(db_path)
    db.execute("CREATE TABLE IF NOT EXISTS orders (id TEXT, email TEXT, amount REAL, status TEXT)")
    request = urllib.request.Request(
        base_url + "/orders", headers={"Authorization": "Bearer " + TOKEN})
    data = json.loads(urllib.request.urlopen(request).read())
    try:
        for order in data["orders"]:
            db.execute("INSERT INTO orders VALUES (?, ?, ?, ?)",
                       (order["id"], order["email"], float(order["amount"]), order["status"]))
            db.commit()
    finally:
        db.close()
