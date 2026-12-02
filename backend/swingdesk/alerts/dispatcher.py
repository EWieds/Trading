"""Alert dispatch: in-app (DB), Telegram, email (SMTP). Each channel optional and
failure-isolated: one broken channel never blocks the others or the trading loop."""
from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage

import httpx

from ..config import AlertsCfg
from ..db import Notification, session_scope
from ..logging_setup import get_logger, redact

log = get_logger("alerts")
LEVELS = {"info": 0, "warning": 1, "critical": 2}


def telegram_configured() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def email_configured() -> bool:
    return bool(os.environ.get("SMTP_HOST") and os.environ.get("SMTP_TO") and os.environ.get("SMTP_FROM"))


def send_telegram(text: str) -> None:
    tok, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    r = httpx.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                   json={"chat_id": chat, "text": text[:4000], "disable_web_page_preview": True}, timeout=15)
    if r.status_code >= 400:
        raise RuntimeError(f"telegram HTTP {r.status_code}")


def send_email(subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ["SMTP_FROM"], os.environ["SMTP_TO"]
    msg.set_content(body)
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=20) as s:
        if port != 25:
            s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD", ""))
        s.send_message(msg)


class AlertDispatcher:
    def __init__(self, cfg: AlertsCfg, db_name: str = "swingdesk", senders: dict | None = None):
        self.cfg = cfg
        self.db_name = db_name
        self._custom = senders is not None  # tests inject fake senders
        self.senders = senders or {"telegram": lambda t, b: send_telegram(f"{t}\n\n{b}"), "email": send_email}

    def send(self, title: str, body: str, level: str = "info") -> dict:
        status: dict[str, str] = {}
        if LEVELS.get(level, 0) < LEVELS.get(self.cfg.min_level, 0) and level != "critical":
            return {"skipped": "below min level"}
        if self.cfg.in_app or level == "critical":
            status["in_app"] = "ok"
        for ch, enabled, configured in (("telegram", self.cfg.telegram, telegram_configured()),
                                        ("email", self.cfg.email, email_configured())):
            if not enabled:
                continue
            if not configured and not self._custom:
                status[ch] = "not configured"
                continue
            try:
                self.senders[ch](f"[SwingDesk] {title}", body)
                status[ch] = "ok"
            except Exception as e:  # isolate channel failures
                status[ch] = f"failed: {redact(str(e))[:200]}"
                log.warning(f"alert channel {ch} failed", extra={"data": {"error": redact(str(e))[:200]}})
        with session_scope(self.db_name) as s:
            s.add(Notification(level=level, title=title[:250], body=body, channels=status))
        return status

    def test(self) -> dict:
        return self.send("Test alert", "If you can read this, SwingDesk alerts are working.", "info")
