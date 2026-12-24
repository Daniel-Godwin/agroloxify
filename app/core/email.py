"""Sends account emails through Resend's HTTP API.

HTTP rather than SMTP because Render's free services block the SMTP ports.
Without the three settings below nothing is sent, and the features that need
email say so instead of failing quietly.
"""

from __future__ import annotations

import html

import httpx

from app.core.config import settings
from app.core.logging import log

_RESEND_URL = "https://api.resend.com/emails"


def email_enabled() -> bool:
    return bool(settings.resend_api_key and settings.email_from and settings.web_app_url)


def web_link(path: str, token: str) -> str:
    """The token goes after "#", which browsers never send to a server, so it
    stays out of access logs and Referer headers."""
    return f"{settings.web_app_url.rstrip('/')}{path}#token={token}"


async def send_link_email(
    *, to: str, subject: str, intro: str, button: str, link: str, outro: str
) -> None:
    """Runs after the reply is sent, so a failure can only be logged."""
    text = f"{intro}\n\n{button}: {link}\n\n{outro}\n\nAgroloxify"
    body = (
        f"<p>{html.escape(intro)}</p>"
        f'<p><a href="{html.escape(link)}">{html.escape(button)}</a></p>'
        f"<p>{html.escape(outro)}</p><p>Agroloxify</p>"
    )
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                _RESEND_URL,
                headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                json={
                    "from": settings.email_from,
                    "to": [to],
                    "subject": subject,
                    "text": text,
                    "html": body,
                },
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as e:
        log.error("email.refused", subject=subject, status=e.response.status_code)
    except httpx.HTTPError as e:
        log.error("email.failed", subject=subject, error=type(e).__name__)
