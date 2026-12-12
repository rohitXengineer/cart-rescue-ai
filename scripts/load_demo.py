"""Run against a disposable localhost instance. Inserts synthetic sessions."""
import json
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from uuid import uuid4

import httpx
import numpy as np


def score(client):
    body = dict(session_id=uuid4().hex, time_on_page=120, idle_time=20,
                cart_value=45, cost_basis=30, viewed_shipping=True, payment_failures=0)
    start = perf_counter()
    response = client.post("/api/score-session", json=body)
    response.raise_for_status()
    return (perf_counter() - start) * 1000


if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=30) as client:
        score(client)
        with ThreadPoolExecutor(4) as pool:
            times = list(pool.map(score, [client] * 100))
    print(json.dumps({"clients": 4, "requests": len(times),
                      "http_ms": dict(zip(["p50", "p95", "p99"], np.percentile(times, [50, 95, 99]).tolist()))}, indent=2))
