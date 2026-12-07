from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import formataddr
from html import escape
import json
import logging
from pathlib import Path
import secrets
from typing import Protocol

import resend
from resend.exceptions import ResendError

from app.core.config import Settings

logger = logging.getLogger("orbitflow.email")


class EmailDeliveryError(Exception):
    """Raised when an email provider fails to deliver a transactional message."""


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text_body: str
    html_body: str


class EmailProvider(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class ResendEmailProvider:
    """Production HTTPS email provider powered by the official Resend Python SDK."""

    def __init__(self, settings: Settings) -> None:
        self.api_key = settings.resend_api_key.strip()
        self.from_email = settings.email_from.strip()
        self.from_name = settings.email_from_name.strip()

    def send(self, message: EmailMessage) -> None:
        if not self.api_key or not self.from_email:
            raise EmailDeliveryError("Resend email provider is not configured.")

        sender = (
            formataddr((self.from_name, self.from_email))
            if self.from_name
            else self.from_email
        )
        resend.api_key = self.api_key
        params: resend.Emails.SendParams = {
            "from": sender,
            "to": [message.to],
            "subject": message.subject,
            "html": message.html_body,
            "text": message.text_body,
        }
        try:
            resend.Emails.send(params)
        except (ResendError, OSError, RuntimeError, ValueError) as exc:
            logger.error("Resend email delivery failed (%s)", type(exc).__name__)
            raise EmailDeliveryError("Unable to send email at this time.") from exc


class LocalFileEmailProvider:
    """Development-only local email sink writing messages to disk without logging secrets."""

    def __init__(self, outbox_dir: str) -> None:
        self.outbox_dir = Path(outbox_dir)

    def send(self, message: EmailMessage) -> None:
        try:
            self.outbox_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            file_path = self.outbox_dir / f"{stamp}_{secrets.token_hex(6)}.json"
            payload = {
                "to": message.to,
                "subject": message.subject,
                "textBody": message.text_body,
                "htmlBody": message.html_body,
                "createdAt": datetime.now(timezone.utc).isoformat(),
            }
            file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:
            logger.error("Local file email delivery failed (%s)", type(exc).__name__)
            raise EmailDeliveryError("Unable to store development email.") from exc


class InMemoryEmailProvider:
    """In-memory email provider for automated tests."""

    def __init__(self) -> None:
        self.outbox: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.outbox.append(message)


def build_email_provider(settings: Settings) -> EmailProvider:
    """Instantiate the configured email provider."""
    if settings.email_provider == "resend":
        return ResendEmailProvider(settings)
    if settings.email_provider == "memory":
        return InMemoryEmailProvider()
    return LocalFileEmailProvider(settings.email_local_outbox_dir)


class EmailService:
    """Transactional email templates and delivery orchestration."""

    def __init__(self, provider: EmailProvider) -> None:
        self.provider = provider

    def send_verification_email(
        self,
        *,
        to_email: str,
        full_name: str,
        verify_url: str,
        expires_hours: int,
    ) -> None:
        safe_name = escape(full_name)
        safe_url = escape(verify_url, quote=True)
        subject = "Verify your Orbit Flow email address"
        text_body = (
            f"Hi {full_name},\n\n"
            "Thank you for registering with Orbit Flow. Please verify your email address "
            "using the single-use link below:\n\n"
            f"{verify_url}\n\n"
            f"This verification link expires in {expires_hours} hours. "
            "If you did not create an Orbit Flow account, you can safely ignore this message.\n"
        )
        html_body = (
            "<div style=\"font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1b281f;\">"
            "<h2 style=\"color:#1c4727;\">Verify your Orbit Flow email</h2>"
            f"<p>Hi {safe_name},</p>"
            "<p>Please confirm your email address to activate your Orbit Flow account:</p>"
            f"<p style=\"margin:24px 0;\"><a href=\"{safe_url}\" "
            "style=\"background:#28783a;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;\">"
            "Verify Email Address</a></p>"
            f"<p style=\"font-size:13px;color:#5d6960;\">This single-use link expires in {expires_hours} hours.</p>"
            "<p style=\"font-size:13px;color:#5d6960;\">If you did not sign up, you may safely ignore this email.</p>"
            "</div>"
        )
        self.provider.send(
            EmailMessage(
                to=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
        )

    def send_password_reset_email(
        self,
        *,
        to_email: str,
        full_name: str,
        reset_url: str,
        expires_minutes: int,
    ) -> None:
        safe_name = escape(full_name)
        safe_url = escape(reset_url, quote=True)
        subject = "Reset your Orbit Flow password"
        text_body = (
            f"Hi {full_name},\n\n"
            "We received a request to reset your Orbit Flow password. Use the single-use link below "
            "to choose a new password:\n\n"
            f"{reset_url}\n\n"
            f"This password reset link expires in {expires_minutes} minutes and will invalidate all active sessions. "
            "If you did not request a password reset, you can safely ignore this email.\n"
        )
        html_body = (
            "<div style=\"font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1b281f;\">"
            "<h2 style=\"color:#1c4727;\">Reset your Orbit Flow password</h2>"
            f"<p>Hi {safe_name},</p>"
            "<p>Click below to set a new password for your account:</p>"
            f"<p style=\"margin:24px 0;\"><a href=\"{safe_url}\" "
            "style=\"background:#28783a;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;\">"
            "Reset Password</a></p>"
            f"<p style=\"font-size:13px;color:#5d6960;\">This single-use link expires in {expires_minutes} minutes. Resetting your password revokes all existing sessions.</p>"
            "<p style=\"font-size:13px;color:#5d6960;\">If you did not request this, no changes have been made.</p>"
            "</div>"
        )
        self.provider.send(
            EmailMessage(
                to=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
        )

    def send_workspace_invitation_email(
        self,
        *,
        to_email: str,
        workspace_name: str,
        inviter_name: str,
        role: str,
        accept_url: str,
        expires_hours: int,
    ) -> None:
        safe_ws = escape(workspace_name)
        safe_inviter = escape(inviter_name)
        safe_role = escape(role)
        safe_url = escape(accept_url, quote=True)
        subject = f"Invitation to join {workspace_name} on Orbit Flow"
        text_body = (
            f"Hi,\n\n"
            f"{inviter_name} invited you to join the \"{workspace_name}\" workspace on Orbit Flow as {role}.\n\n"
            f"Accept the invitation using the single-use link below:\n\n"
            f"{accept_url}\n\n"
            f"This invitation expires in {expires_hours} hours. "
            "If you were not expecting this invitation, you can safely ignore this email.\n"
        )
        html_body = (
            "<div style=\"font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1b281f;\">"
            "<h2 style=\"color:#1c4727;\">Workspace Invitation</h2>"
            f"<p><strong>{safe_inviter}</strong> invited you to join <strong>{safe_ws}</strong> as <strong>{safe_role}</strong>.</p>"
            f"<p style=\"margin:24px 0;\"><a href=\"{safe_url}\" "
            "style=\"background:#28783a;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;\">"
            "Accept Invitation</a></p>"
            f"<p style=\"font-size:13px;color:#5d6960;\">This single-use link expires in {expires_hours} hours.</p>"
            "<p style=\"font-size:13px;color:#5d6960;\">If you were not expecting this invitation, you may ignore this email.</p>"
            "</div>"
        )
        self.provider.send(
            EmailMessage(
                to=to_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
            )
        )
