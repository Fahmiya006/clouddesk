"""Sending email over SMTP. Locally this goes to Mailpit (free, nothing leaves your machine)."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def send_email(to: list[str], subject: str, body: str) -> None:
    """Send a plain-text email. Raises on failure so the Celery task can retry."""
    if not to:
        return
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.mail_from
    message["To"] = ", ".join(to)
    # Line breaks in a header would be rejected (or worse, inject headers): remove them.
    message["Subject"] = " ".join(subject.split())
    message.set_content(body)

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username and settings.smtp_password:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)
    # Log the number of recipients, not their addresses (personal data).
    logger.info("Email sent to %d recipient(s): %s", len(to), subject)
