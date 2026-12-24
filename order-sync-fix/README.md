# Fixing an order sync script that keeps breaking

A practice project. `before.py` is a small script that copies orders from a
shop's API into a database, with faults that are common in real scripts.
`after.py` is the repaired version. The script, the API and the orders were all
made up for this exercise.

## What was wrong

| Problem in `before.py` | What `after.py` does |
|---|---|
| Reads only the first page: 20 of 57 orders | Follows every page |
| One bad amount ("N/A") stops the whole run | Sets that order aside in `rejected.csv` with the reason and carries on |
| Running it again adds every order again | Updates orders that already exist |
| Any server error ends the run | Retries server errors and rate limits with growing waits, up to 5 attempts |
| A failed run leaves half the data behind | Fetches everything first, then saves all of it or none |
| Stores money as decimals that can drift | Stores whole cents |
| Access token written in the code | Reads the token from the environment |

## Result

Run twice against the test API, the original stored 32 rows for 16 orders. The
repaired script stored all 56 valid orders once and reported the bad one, even
though the API returned a server error and a rate limit along the way.

## Try it

Tested on Python 3.12. No packages needed.

```bash
python -m unittest -v
```

The 10 tests start a local API, show the original failing and check the repair.
To use the script on a real API with the same response format:

```bash
ORDERS_API_TOKEN=... python after.py https://api.example.com orders.db
```

## Limits

- It holds all orders in memory before saving. That suits thousands of orders;
  millions would need batches.
- It fetches everything each time. If the API can filter by date, fetching only
  recent changes would be faster.
- An order deleted from the API stays in the database.
