"""Generate sample session events and call the Cart Rescue API endpoints.

Usage:
    python scripts/generate_sample_events.py
"""
from __future__ import annotations

import time
import uuid
import random
import asyncio

import httpx

API_BASE = "http://127.0.0.1:8000"


async def send_events(session_id: str) -> None:
    async with httpx.AsyncClient() as client:
        # page view
        await client.post(f"{API_BASE}/api/v1/event", json={
            "session_id": session_id,
            "type": "page_view",
            "duration": 45.0,
        })

        # view shipping
        await client.post(f"{API_BASE}/api/v1/event", json={
            "session_id": session_id,
            "type": "view_shipping",
            "duration": 0,
        })

        # cart update
        await client.post(f"{API_BASE}/api/v1/event", json={
            "session_id": session_id,
            "type": "cart_update",
            "cart_value": 249.99,
        })

        # failed payment attempts
        for _ in range(random.choice([0, 1, 2])):
            await client.post(f"{API_BASE}/api/v1/event", json={
                "session_id": session_id,
                "type": "payment_attempt",
                "success": False,
            })

        # final evaluation
        resp = await client.post(f"{API_BASE}/api/v1/evaluate-session", json={
            "session_id": session_id,
            "cost_basis": 150.0,
            "customer_id": "demo-cust",
            "customer_eligible": True,
            "discount_budget_remaining": 20.0,
            "is_holdout_control": False,
            "email": "shopper@example.com",
        })
        print("Evaluation response:", resp.json())


def main() -> None:
    session_id = f"sess-{uuid.uuid4().hex[:8]}"
    asyncio.run(send_events(session_id))


if __name__ == "__main__":
    main()
