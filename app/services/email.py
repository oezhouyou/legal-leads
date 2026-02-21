import logging
from email.message import EmailMessage

import aiosmtplib

from app.config import settings

logger = logging.getLogger(__name__)


async def _send(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.smtp_host,
            port=settings.smtp_port,
            use_tls=False,
        )
    except Exception:
        logger.exception("Failed to send email to %s", to)


async def send_prospect_confirmation(email: str, first_name: str) -> None:
    await _send(
        to=email,
        subject="We received your submission",
        body=(
            f"Hi {first_name},\n\n"
            "Thank you for submitting your information. "
            "An attorney will review your case and reach out to you shortly.\n\n"
            "Best regards,\nThe Legal Team"
        ),
    )


async def send_attorney_notification(
    first_name: str, last_name: str, email: str
) -> None:
    await _send(
        to=settings.attorney_notification_email,
        subject=f"New lead: {first_name} {last_name}",
        body=(
            f"A new lead has been submitted:\n\n"
            f"Name: {first_name} {last_name}\n"
            f"Email: {email}\n\n"
            "Please log in to the internal dashboard to review."
        ),
    )
