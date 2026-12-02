"""Structured (JSON-lines) logging with secret redaction."""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone

from .config import swingdesk_home

_SECRET_ENV_KEYS = ("KEY", "SECRET", "TOKEN", "PASSWORD")
_PATTERNS = [
    re.compile(r"(APCA-API-(?:KEY-ID|SECRET-KEY)['\"]?\s*[:=]\s*['\"]?)([^'\",\s}]+)", re.I),
    re.compile(r"(bot)(\d{6,}:[A-Za-z0-9_-]{20,})"),
]


def _secret_values() -> list[str]:
    vals = []
    for k, v in os.environ.items():
        if v and len(v) >= 8 and any(s in k.upper() for s in _SECRET_ENV_KEYS):
            vals.append(v)
    return vals


def redact(text: str) -> str:
    for v in _secret_values():
        text = text.replace(v, "***")
    for p in _PATTERNS:
        text = p.sub(lambda m: m.group(1) + "***", text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "data", None)
        if extra:
            payload["data"] = extra
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return redact(json.dumps(payload, default=str))


_configured = False


def setup_logging(level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    root = logging.getLogger()
    root.setLevel(level)
    fmt = JsonFormatter()
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    log_dir = swingdesk_home() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(log_dir / "swingdesk.jsonl")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    for noisy in ("yfinance", "urllib3", "httpx", "apscheduler", "peewee"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"swingdesk.{name}")


def log_event(logger: logging.Logger, msg: str, **data) -> None:
    logger.info(msg, extra={"data": data})
