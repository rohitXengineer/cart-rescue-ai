"""
Outbound notification service for Cart Rescue AI.

Supports SendGrid email, Twilio SMS, and Twilio WhatsApp. Falls back to
mock mode (log-only) when credentials are absent, so local development and
CI never require live API keys.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Final, Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

DEFAULT_MAX_RETRIES: Final[int] = 3
DEFAULT_RETRY_BACKOFF_SEC: Final[float] = 0.5
DEFAULT_FROM_EMAIL: Final[str] = "noreply@cartrescue.ai"


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------


class NotificationChannel(str, Enum):
    EMAIL = "email"
    SMS = "sms"
    WHATSAPP = "whatsapp"


@dataclass(frozen=True)
class NotificationRequest:
    """Payload for a single outbound notification."""

    channel: NotificationChannel
    recipient: str
    subject: str = ""
    body: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class NotificationResult:
    """Structured delivery outcome returned to callers."""

    success: bool
    channel: NotificationChannel
    recipient: str
    message_id: Optional[str] = None
    error: Optional[str] = None
    mock: bool = False
    attempts: int = 1


class NotificationError(Exception):
    """Raised when notification delivery fails after all retries."""


# ---------------------------------------------------------------------------
# Credential bundle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _ProviderCredentials:
    sendgrid_api_key: Optional[str]
    sendgrid_from_email: str
    twilio_account_sid: Optional[str]
    twilio_auth_token: Optional[str]
    twilio_phone_number: Optional[str]
    twilio_whatsapp_number: Optional[str]

    @property
    def sendgrid_ready(self) -> bool:
        return bool(self.sendgrid_api_key and self.sendgrid_from_email)

    @property
    def twilio_ready(self) -> bool:
        return bool(
            self.twilio_account_sid
            and self.twilio_auth_token
            and self.twilio_phone_number
        )

    @property
    def twilio_whatsapp_ready(self) -> bool:
        return self.twilio_ready and bool(self.twilio_whatsapp_number)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class NotificationService:
    """
    Multi-channel notification dispatcher with automatic mock fallback.

    Instantiate once at FastAPI startup::

        service = NotificationService()
        result = service.send_email("user@example.com", "Cart saved!", body="...")
    """

    def __init__(
        self,
        env_path: Path | str | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_backoff_sec: float = DEFAULT_RETRY_BACKOFF_SEC,
    ) -> None:
        if env_path is not None:
            load_dotenv(env_path)
        else:
            load_dotenv()

        self._max_retries = max(1, max_retries)
        self._retry_backoff_sec = retry_backoff_sec
        self._credentials = self._load_credentials()

        if not self._credentials.sendgrid_ready:
            logger.warning("SendGrid credentials missing — email will run in mock mode.")
        if not self._credentials.twilio_ready:
            logger.warning("Twilio SMS credentials missing — SMS will run in mock mode.")
        if not self._credentials.twilio_whatsapp_ready:
            logger.warning("Twilio WhatsApp credentials missing — WhatsApp will run in mock mode.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def send(self, request: NotificationRequest) -> NotificationResult:
        """Dispatch a notification on the requested channel."""
        if request.channel is NotificationChannel.EMAIL:
            return self.send_email(request.recipient, request.subject, request.body)
        if request.channel is NotificationChannel.SMS:
            return self.send_sms(request.recipient, request.body)
        if request.channel is NotificationChannel.WHATSAPP:
            return self.send_whatsapp(request.recipient, request.body)
        raise NotificationError(f"Unsupported channel: {request.channel}")

    def send_email(self, recipient: str, subject: str, body: str) -> NotificationResult:
        """Send an email via SendGrid (or mock)."""
        self._validate_recipient(recipient, "email recipient")

        if not self._credentials.sendgrid_ready:
            return self._mock_send(NotificationChannel.EMAIL, recipient, subject, body)

        return self._with_retry(
            channel=NotificationChannel.EMAIL,
            recipient=recipient,
            sender=self._send_email_live,
            recipient_arg=recipient,
            subject=subject,
            body=body,
        )

    def send_sms(self, recipient: str, body: str) -> NotificationResult:
        """Send an SMS via Twilio (or mock)."""
        self._validate_recipient(recipient, "SMS recipient")

        if not self._credentials.twilio_ready:
            return self._mock_send(NotificationChannel.SMS, recipient, body=body)

        return self._with_retry(
            channel=NotificationChannel.SMS,
            recipient=recipient,
            sender=self._send_sms_live,
            recipient_arg=recipient,
            body=body,
        )

    def send_whatsapp(self, recipient: str, body: str) -> NotificationResult:
        """Send a WhatsApp message via Twilio (or mock)."""
        self._validate_recipient(recipient, "WhatsApp recipient")

        if not self._credentials.twilio_whatsapp_ready:
            return self._mock_send(NotificationChannel.WHATSAPP, recipient, body=body)

        return self._with_retry(
            channel=NotificationChannel.WHATSAPP,
            recipient=recipient,
            sender=self._send_whatsapp_live,
            recipient_arg=recipient,
            body=body,
        )

    @property
    def is_mock_mode(self) -> bool:
        """True when every configured channel lacks credentials."""
        creds = self._credentials
        return not (
            creds.sendgrid_ready
            or creds.twilio_ready
            or creds.twilio_whatsapp_ready
        )

    # ------------------------------------------------------------------
    # Live providers
    # ------------------------------------------------------------------

    def _send_email_live(self, recipient: str, subject: str, body: str) -> str:
        try:
            from sendgrid import SendGridAPIClient
            from sendgrid.helpers.mail import Mail
        except ImportError as exc:
            raise NotificationError(
                "sendgrid package is not installed. Run: pip install sendgrid"
            ) from exc

        message = Mail(
            from_email=self._credentials.sendgrid_from_email,
            to_emails=recipient,
            subject=subject,
            plain_text_content=body,
        )
        client = SendGridAPIClient(self._credentials.sendgrid_api_key)
        response = client.send(message)

        if response.status_code >= 400:
            raise NotificationError(
                f"SendGrid returned HTTP {response.status_code}: {response.body}"
            )

        message_id = response.headers.get("X-Message-Id", "sendgrid-unknown")
        logger.info("Email sent to %s (message_id=%s)", recipient, message_id)
        return str(message_id)

    def _send_sms_live(self, recipient: str, body: str) -> str:
        message = self._twilio_client().messages.create(
            body=body,
            from_=self._credentials.twilio_phone_number,
            to=recipient,
        )
        logger.info("SMS sent to %s (sid=%s)", recipient, message.sid)
        return str(message.sid)

    def _send_whatsapp_live(self, recipient: str, body: str) -> str:
        to_address = recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"
        message = self._twilio_client().messages.create(
            body=body,
            from_=self._credentials.twilio_whatsapp_number,
            to=to_address,
        )
        logger.info("WhatsApp sent to %s (sid=%s)", recipient, message.sid)
        return str(message.sid)

    def _twilio_client(self) -> Any:
        try:
            from twilio.rest import Client
        except ImportError as exc:
            raise NotificationError(
                "twilio package is not installed. Run: pip install twilio"
            ) from exc

        return Client(
            self._credentials.twilio_account_sid,
            self._credentials.twilio_auth_token,
        )

    # ------------------------------------------------------------------
    # Retry / mock helpers
    # ------------------------------------------------------------------

    def _with_retry(
        self,
        channel: NotificationChannel,
        recipient: str,
        sender: Callable[..., str],
        **kwargs: Any,
    ) -> NotificationResult:
        last_error: Optional[str] = None

        for attempt in range(1, self._max_retries + 1):
            try:
                message_id = sender(**kwargs)
                return NotificationResult(
                    success=True,
                    channel=channel,
                    recipient=recipient,
                    message_id=message_id,
                    attempts=attempt,
                )
            except Exception as exc:
                last_error = str(exc)
                logger.warning(
                    "%s delivery attempt %d/%d to %s failed: %s",
                    channel.value,
                    attempt,
                    self._max_retries,
                    recipient,
                    last_error,
                )
                if attempt < self._max_retries:
                    time.sleep(self._retry_backoff_sec * (2 ** (attempt - 1)))

        return NotificationResult(
            success=False,
            channel=channel,
            recipient=recipient,
            error=last_error,
            attempts=self._max_retries,
        )

    def _mock_send(
        self,
        channel: NotificationChannel,
        recipient: str,
        subject: str = "",
        body: str = "",
    ) -> NotificationResult:
        logger.info(
            "[MOCK %s] to=%s subject=%r body=%r",
            channel.value.upper(),
            recipient,
            subject or None,
            body[:200] + ("…" if len(body) > 200 else ""),
        )
        return NotificationResult(
            success=True,
            channel=channel,
            recipient=recipient,
            message_id=f"mock-{channel.value}-{int(time.time())}",
            mock=True,
        )

    @staticmethod
    def _load_credentials() -> _ProviderCredentials:
        return _ProviderCredentials(
            sendgrid_api_key=os.getenv("SENDGRID_API_KEY") or None,
            sendgrid_from_email=os.getenv("SENDGRID_FROM_EMAIL", DEFAULT_FROM_EMAIL),
            twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID") or None,
            twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN") or None,
            twilio_phone_number=os.getenv("TWILIO_PHONE_NUMBER") or None,
            twilio_whatsapp_number=os.getenv("TWILIO_WHATSAPP_NUMBER") or None,
        )

    @staticmethod
    def _validate_recipient(recipient: str, label: str) -> None:
        if not recipient or not recipient.strip():
            raise NotificationError(f"Missing {label}.")


# ---------------------------------------------------------------------------
# Smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    service = NotificationService()
    print(f"Mock mode (all channels): {service.is_mock_mode}")

    for result in (
        service.send_email("shopper@example.com", "Complete your cart", "Your items are waiting."),
        service.send_sms("+15551234567", "Your cart is about to expire."),
        service.send_whatsapp("+15551234567", "Need help checking out? Reply YES."),
    ):
        print(result)
