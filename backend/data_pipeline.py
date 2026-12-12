"""
Real-time session event ingest and feature extraction.

Maintains an in-memory session store and exposes a simple API to ingest
clickstream/cart/payment events and materialize `ClickstreamFeatures` for
scoring by `MLRiskEngine`.
"""
from __future__ import annotations

import atexit
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

from backend.ml_risk_engine import ClickstreamFeatures


@dataclass
class SessionState:
    session_id: str
    time_on_page: float = 0.0
    idle_time: float = 0.0
    payment_failures: int = 0
    cart_value: float = 0.0
    viewed_shipping: bool = False
    last_event_ts: float = field(default_factory=time.time)

    def ingest(self, event: dict) -> None:
        """Apply an incoming event to update session aggregates.

        Expected event types:
        - `page_view` with `duration` (seconds)
        - `idle` with `duration`
        - `cart_update` with `cart_value`
        - `payment_attempt` with `success` (bool)
        - `view_shipping` boolean flag
        """
        self.last_event_ts = time.time()
        typ = event.get("type")
        if typ == "page_view":
            self.time_on_page += float(event.get("duration", 0.0))
        elif typ == "idle":
            self.idle_time += float(event.get("duration", 0.0))
        elif typ in ("cart_update", "checkout_start"):
            self.cart_value = float(event.get("cart_value", self.cart_value))
        elif typ == "payment_attempt":
            success = event.get("success")
            if success is False:
                self.payment_failures += 1
        elif typ == "view_shipping":
            self.viewed_shipping = bool(event.get("viewed", True))

    def to_features(self) -> ClickstreamFeatures:
        return ClickstreamFeatures(
            time_on_page=self.time_on_page,
            idle_time=self.idle_time,
            payment_failures=self.payment_failures,
            cart_value=self.cart_value,
            viewed_shipping=self.viewed_shipping,
        )


class SessionStore:
    """In-memory session store with basic TTL cleanup."""

    def __init__(self, ttl_seconds: int = 3_600, max_sessions: int = 50_000) -> None:
        self._store: Dict[str, SessionState] = {}
        self._ttl = ttl_seconds
        self._max = max_sessions
        self._lock = threading.Lock()
        self._running = True
        self._cleaner = threading.Thread(target=self._cleanup_loop, daemon=True)
        self._cleaner.start()

    def ingest_event(self, session_id: str, event: dict) -> SessionState:
        with self._lock:
            if session_id not in self._store:
                if len(self._store) >= self._max:
                    oldest = min(self._store.values(), key=lambda s: s.last_event_ts)
                    del self._store[oldest.session_id]
                self._store[session_id] = SessionState(session_id=session_id)
            state = self._store[session_id]
            state.ingest(event)
            return state

    def get_features(self, session_id: str) -> Optional[ClickstreamFeatures]:
        with self._lock:
            state = self._store.get(session_id)
            if not state:
                return None
            return state.to_features()

    def get_all_sessions(self) -> list[SessionState]:
        with self._lock:
            return list(self._store.values())

    def _cleanup_loop(self) -> None:
        while self._running:
            now = time.time()
            with self._lock:
                expired = [sid for sid, s in self._store.items() if now - s.last_event_ts > self._ttl]
                for sid in expired:
                    del self._store[sid]
            time.sleep(min(60, max(1, int(self._ttl / 10))))

    def stop(self) -> None:
        self._running = False

    def __enter__(self) -> SessionStore:
        return self

    def __exit__(self, *args: object) -> None:
        self.stop()


# Module-level singleton for app integration
DEFAULT_SESSION_STORE = SessionStore()
atexit.register(DEFAULT_SESSION_STORE.stop)


def ingest_event(session_id: str, event: dict) -> ClickstreamFeatures:
    """Ingest an event and return the updated feature vector."""
    state = DEFAULT_SESSION_STORE.ingest_event(session_id, event)
    return state.to_features()
