from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.enums import NotificationStatus
from app.models.operations import Notification

logger = logging.getLogger(__name__)

SUPPORTED_CHANNELS = frozenset({"in_app", "email", "web_push"})
_email_adapter = TypeAdapter(EmailStr)


class PermanentDeliveryError(RuntimeError):
    """A retry cannot fix the payload or provider configuration."""


class TransientDeliveryError(RuntimeError):
    """The provider may accept the same delivery on a later attempt."""


@dataclass(frozen=True, slots=True)
class DeliveryOutcome:
    notification_id: uuid.UUID
    status: NotificationStatus
    attempted: bool
    retry_after_seconds: int | None = None


@dataclass(frozen=True, slots=True)
class SMTPConfiguration:
    host: str
    port: int
    username: str | None
    password: str | None
    use_ssl: bool
    starttls: bool


async def enqueue_notification(
    session: AsyncSession,
    *,
    channel: str,
    kind: str,
    dedupe_key: str,
    payload: dict[str, Any],
    ticket_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
) -> Notification:
    """Persist a notification inside the caller's transaction.

    The unique dedupe key makes event-handler retries safe. This function deliberately does
    not commit: ticket state, outbox event and notification must become durable together.
    """
    normalized_channel = channel.strip().lower()
    normalized_kind = kind.strip()
    normalized_key = dedupe_key.strip()
    if normalized_channel not in SUPPORTED_CHANNELS:
        raise ValueError(f"Unsupported notification channel: {normalized_channel}")
    if not normalized_kind or len(normalized_kind) > 50:
        raise ValueError("Notification kind must contain 1 to 50 characters")
    if not normalized_key or len(normalized_key) > 160:
        raise ValueError("Notification dedupe_key must contain 1 to 160 characters")
    if not isinstance(payload, dict):
        raise TypeError("Notification payload must be a JSON object")

    inserted_id = await session.scalar(
        pg_insert(Notification)
        .values(
            id=uuid.uuid4(),
            ticket_id=ticket_id,
            user_id=user_id,
            channel=normalized_channel,
            kind=normalized_kind,
            status=NotificationStatus.PENDING,
            dedupe_key=normalized_key,
            payload=payload,
            attempts=0,
        )
        .on_conflict_do_nothing(index_elements=[Notification.dedupe_key])
        .returning(Notification.id)
    )
    if inserted_id is not None:
        notification = await session.get(Notification, inserted_id)
    else:
        notification = await session.scalar(
            select(Notification).where(Notification.dedupe_key == normalized_key)
        )
    if notification is None:  # Defensive: the insert/select run in the same transaction.
        raise RuntimeError("Notification deduplication did not return a row")
    if inserted_id is None and (
        notification.channel != normalized_channel
        or notification.kind != normalized_kind
        or notification.ticket_id != ticket_id
        or notification.user_id != user_id
        or notification.payload != payload
    ):
        raise ValueError("Notification dedupe_key was reused with different content")
    return notification


async def pending_notification_ids(
    session: AsyncSession,
    *,
    limit: int | None = None,
    now: datetime | None = None,
) -> list[uuid.UUID]:
    """Return due work; row locking prevents overlapping scanners selecting the same rows."""
    settings = get_settings()
    due_at = now or datetime.now(UTC)
    statement = (
        select(Notification.id)
        .where(
            Notification.status == NotificationStatus.PENDING,
            or_(
                Notification.next_attempt_at.is_(None),
                Notification.next_attempt_at <= due_at,
            ),
        )
        .order_by(Notification.created_at, Notification.id)
        .with_for_update(skip_locked=True)
        .limit(limit or settings.notification_batch_size)
    )
    return list((await session.scalars(statement)).all())


async def deliver_notification(
    session: AsyncSession,
    notification_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> DeliveryOutcome:
    """Attempt one durable delivery and update retry state in the current transaction."""
    settings = get_settings()
    current_time = now or datetime.now(UTC)
    notification = await session.scalar(
        select(Notification)
        .where(Notification.id == notification_id)
        .with_for_update()
    )
    if notification is None:
        raise PermanentDeliveryError("Notification does not exist")
    if notification.status != NotificationStatus.PENDING:
        return DeliveryOutcome(notification.id, notification.status, attempted=False)
    if notification.next_attempt_at and notification.next_attempt_at > current_time:
        remaining = max(1, int((notification.next_attempt_at - current_time).total_seconds()))
        return DeliveryOutcome(
            notification.id,
            notification.status,
            attempted=False,
            retry_after_seconds=remaining,
        )

    notification.attempts += 1
    try:
        await _dispatch(notification, settings)
    except PermanentDeliveryError as exc:
        notification.status = NotificationStatus.FAILED
        notification.next_attempt_at = None
        notification.last_error = _safe_error(exc)
        logger.warning(
            "Notification permanently failed",
            extra={
                "notification_id": str(notification.id),
                "channel": notification.channel,
                "attempt": notification.attempts,
                "error_type": type(exc).__name__,
            },
        )
        return DeliveryOutcome(notification.id, notification.status, attempted=True)
    except (TransientDeliveryError, OSError) as exc:
        notification.last_error = _safe_error(exc)
        if notification.attempts >= settings.notification_max_attempts:
            notification.status = NotificationStatus.FAILED
            notification.next_attempt_at = None
            logger.error(
                "Notification exhausted retry limit",
                extra={
                    "notification_id": str(notification.id),
                    "channel": notification.channel,
                    "attempt": notification.attempts,
                    "error_type": type(exc).__name__,
                },
            )
            return DeliveryOutcome(notification.id, notification.status, attempted=True)
        delay = _retry_delay(notification.attempts, settings)
        notification.next_attempt_at = current_time + timedelta(seconds=delay)
        logger.warning(
            "Notification delivery will retry",
            extra={
                "notification_id": str(notification.id),
                "channel": notification.channel,
                "attempt": notification.attempts,
                "retry_after_seconds": delay,
                "error_type": type(exc).__name__,
            },
        )
        return DeliveryOutcome(
            notification.id,
            notification.status,
            attempted=True,
            retry_after_seconds=delay,
        )
    except Exception as exc:  # Provider bugs are recorded, never reported as success.
        notification.status = NotificationStatus.FAILED
        notification.next_attempt_at = None
        notification.last_error = f"{type(exc).__name__}: unexpected delivery failure"
        logger.error(
            "Unexpected notification delivery failure",
            extra={
                "notification_id": str(notification.id),
                "channel": notification.channel,
                "attempt": notification.attempts,
                "error_type": type(exc).__name__,
            },
        )
        return DeliveryOutcome(notification.id, notification.status, attempted=True)

    notification.status = NotificationStatus.SENT
    notification.sent_at = current_time
    notification.next_attempt_at = None
    notification.last_error = None
    logger.info(
        "Notification delivered",
        extra={
            "notification_id": str(notification.id),
            "channel": notification.channel,
            "attempt": notification.attempts,
        },
    )
    return DeliveryOutcome(notification.id, notification.status, attempted=True)


async def _dispatch(notification: Notification, settings: Settings) -> None:
    if notification.channel == "in_app":
        # The database row is the durable in-app delivery. It remains stored after SENT.
        return
    if notification.channel == "email":
        await _deliver_email(notification, settings)
        return
    if notification.channel == "web_push":
        await _deliver_web_push(notification, settings)
        return
    raise PermanentDeliveryError("Unsupported notification channel")


async def _deliver_email(notification: Notification, settings: Settings) -> None:
    if not settings.smtp_url or not settings.email_from:
        raise PermanentDeliveryError("SMTP provider is not configured")
    configuration = _parse_smtp_url(settings.smtp_url)
    payload = notification.payload
    recipients = _email_recipients(payload.get("to"))
    subject = payload.get("subject")
    text_body = payload.get("text")
    html_body = payload.get("html")
    if (
        not isinstance(subject, str)
        or not subject.strip()
        or len(subject) > 998
        or "\r" in subject
        or "\n" in subject
    ):
        raise PermanentDeliveryError("Email subject is missing or invalid")
    if not isinstance(text_body, str) or not text_body.strip():
        raise PermanentDeliveryError("Email text body is missing")
    if html_body is not None and not isinstance(html_body, str):
        raise PermanentDeliveryError("Email HTML body must be a string")

    try:
        sender = str(_email_adapter.validate_python(settings.email_from))
    except ValidationError as exc:
        raise PermanentDeliveryError("QUEUELESS_EMAIL_FROM is invalid") from exc

    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject.strip()
    message["X-QueueLess-Notification-ID"] = str(notification.id)
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")

    try:
        await asyncio.to_thread(
            _send_email_sync,
            configuration,
            message,
            settings.smtp_timeout_seconds,
        )
    except smtplib.SMTPAuthenticationError as exc:
        raise PermanentDeliveryError("SMTP authentication was rejected") from exc
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as exc:
        raise PermanentDeliveryError("SMTP rejected sender or recipient") from exc
    except smtplib.SMTPResponseException as exc:
        if 400 <= exc.smtp_code < 500:
            raise TransientDeliveryError(f"SMTP temporary response {exc.smtp_code}") from exc
        raise PermanentDeliveryError(f"SMTP permanent response {exc.smtp_code}") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise TransientDeliveryError("SMTP connection or protocol failure") from exc


async def _deliver_web_push(notification: Notification, settings: Settings) -> None:
    gateway_url = (settings.web_push_gateway_url or "").strip()
    gateway_token = (
        settings.web_push_gateway_token.get_secret_value()
        if settings.web_push_gateway_token is not None
        else ""
    )
    if not gateway_url or not gateway_token:
        raise PermanentDeliveryError("Web Push gateway provider is not configured")
    parsed = urlsplit(gateway_url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise PermanentDeliveryError("Web Push gateway URL is invalid")
    if settings.environment == "production" and parsed.scheme != "https":
        raise PermanentDeliveryError("Web Push gateway must use HTTPS in production")

    subscription = notification.payload.get("subscription")
    message = notification.payload.get("notification")
    if not isinstance(subscription, dict) or not isinstance(subscription.get("endpoint"), str):
        raise PermanentDeliveryError("Web Push subscription is missing or invalid")
    endpoint = urlsplit(subscription["endpoint"])
    if endpoint.scheme != "https" or not endpoint.hostname:
        raise PermanentDeliveryError("Web Push subscription endpoint must use HTTPS")
    if not isinstance(message, dict):
        raise PermanentDeliveryError("Web Push notification payload is missing")

    try:
        async with httpx.AsyncClient(timeout=settings.smtp_timeout_seconds) as client:
            response = await client.post(
                gateway_url,
                headers={
                    "Authorization": f"Bearer {gateway_token}",
                    "Idempotency-Key": notification.dedupe_key,
                    "Accept": "application/json",
                },
                json={
                    "subscription": subscription,
                    "notification": message,
                    "notification_id": str(notification.id),
                },
            )
    except httpx.TransportError as exc:
        raise TransientDeliveryError("Web Push gateway is temporarily unreachable") from exc

    if 200 <= response.status_code < 300:
        return
    if response.status_code in {408, 425, 429} or response.status_code >= 500:
        raise TransientDeliveryError(
            f"Web Push gateway temporary response {response.status_code}"
        )
    raise PermanentDeliveryError(f"Web Push gateway rejected request ({response.status_code})")


def _parse_smtp_url(value: str) -> SMTPConfiguration:
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise PermanentDeliveryError("QUEUELESS_SMTP_URL is invalid") from exc
    if parsed.scheme not in {"smtp", "smtps"} or not parsed.hostname:
        raise PermanentDeliveryError("QUEUELESS_SMTP_URL must use smtp:// or smtps://")
    query = parse_qs(parsed.query)
    use_ssl = parsed.scheme == "smtps"
    starttls_value = query.get("starttls", ["true" if not use_ssl else "false"])[0]
    if starttls_value.lower() not in {"true", "false", "1", "0", "yes", "no"}:
        raise PermanentDeliveryError("SMTP starttls query parameter is invalid")
    starttls = starttls_value.lower() in {"true", "1", "yes"}
    if use_ssl and starttls:
        raise PermanentDeliveryError("SMTPS and STARTTLS cannot both be enabled")
    username = unquote(parsed.username) if parsed.username else None
    password = unquote(parsed.password) if parsed.password else None
    if username and password is None:
        raise PermanentDeliveryError("SMTP password is required when username is set")
    return SMTPConfiguration(
        host=parsed.hostname,
        port=port or (465 if use_ssl else 587),
        username=username,
        password=password,
        use_ssl=use_ssl,
        starttls=starttls,
    )


def _send_email_sync(
    configuration: SMTPConfiguration,
    message: EmailMessage,
    timeout: int,
) -> None:
    context = ssl.create_default_context()
    client_type = smtplib.SMTP_SSL if configuration.use_ssl else smtplib.SMTP
    kwargs: dict[str, Any] = {
        "host": configuration.host,
        "port": configuration.port,
        "timeout": timeout,
    }
    if configuration.use_ssl:
        kwargs["context"] = context
    with client_type(**kwargs) as client:
        client.ehlo()
        if configuration.starttls:
            client.starttls(context=context)
            client.ehlo()
        if configuration.username:
            client.login(configuration.username, configuration.password or "")
        client.send_message(message)


def _email_recipients(value: Any) -> list[str]:
    raw_values = [value] if isinstance(value, str) else value
    if not isinstance(raw_values, list) or not raw_values or len(raw_values) > 20:
        raise PermanentDeliveryError("Email recipients must be a non-empty list")
    recipients: list[str] = []
    try:
        for item in raw_values:
            recipients.append(str(_email_adapter.validate_python(item)))
    except ValidationError as exc:
        raise PermanentDeliveryError("Email recipient is invalid") from exc
    return recipients


def _retry_delay(attempts: int, settings: Settings) -> int:
    return min(
        settings.notification_retry_max_seconds,
        settings.notification_retry_base_seconds * (2 ** min(max(attempts - 1, 0), 8)),
    )


def _safe_error(exc: Exception) -> str:
    # Never persist provider URLs, credentials, recipients or payloads in last_error.
    message = str(exc).replace("\n", " ").replace("\r", " ").strip()
    return f"{type(exc).__name__}: {message[:400]}"
