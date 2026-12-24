"""A local stand-in for a shop's orders API, including its bad habits.

It serves 57 fictional orders, 20 per page, and misbehaves on purpose:

  * request 2 fails with a 500, request 4 with a 429 (Retry-After: 0)
  * one order has an amount of "N/A"
  * one order appears on two pages, as happens when data shifts between requests
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN = "demo-token"  # fake: only this local server accepts it
PAGE_SIZE = 20
TOTAL_ORDERS = 57
BAD_ORDER_ID = "ORD-0017"
REPEATED_ORDER_ID = "ORD-0020"


def make_orders():
    orders = [
        {
            "id": f"ORD-{n:04d}",
            "email": f"customer{n}@example.com",
            "amount": f"{10 + n}.{(n * 7) % 100:02d}",
            "status": "paid",
        }
        for n in range(1, TOTAL_ORDERS + 1)
    ]
    orders[16]["amount"] = "N/A"
    return orders


def make_pages(orders):
    pages = [orders[i:i + PAGE_SIZE] for i in range(0, len(orders), PAGE_SIZE)]
    pages[1] = [orders[19]] + pages[1]  # ORD-0020 shows up again on page 2
    return pages


class MockApi:
    """Context manager that runs the API on a free local port."""

    def __init__(self, faults=None):
        # {request number: HTTP status to return instead of data}
        self.faults = {2: 500, 4: 429} if faults is None else faults
        self.orders = make_orders()
        self.request_count = 0

    def __enter__(self):
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                api.request_count += 1
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self.reply(401, {"error": "bad token"})
                fault = api.faults.get(api.request_count)
                if fault:
                    return self.reply(fault, {"error": "simulated fault"})
                pages = make_pages(api.orders)
                query = parse_qs(urlparse(self.path).query)
                page = int(query.get("page", ["1"])[0])
                self.reply(200, {
                    "orders": pages[page - 1],
                    "next_page": page + 1 if page < len(pages) else None,
                })

            def reply(self, status, payload):
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                if status == 429:
                    self.send_header("Retry-After", "0")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
