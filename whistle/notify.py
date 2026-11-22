"""Outbound notifications: Slack-compatible webhooks and a generic JSON webhook."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import Notifications

log = logging.getLogger("whistle.notify")


def _slack_blocks(title: str, message: str, fields: list[tuple[str, str]], url: str | None) -> dict:
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": title[:150]}},
        {"type": "section", "text": {"type": "mrkdwn", "text": message[:2900]}},
    ]
    if fields:
        blocks.append(
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*{k}*\n{v}"} for k, v in fields[:10]
                ],
            }
        )
    if url:
        blocks.append(
            {
                "type": "actions",
                "elements": [
                    {"type": "button", "text": {"type": "plain_text", "text": "Open Whistle"},
                     "url": url}
                ],
            }
        )
    return {"blocks": blocks, "text": f"{title}: {message}"[:200]}


def send(
    notifications: Notifications,
    title: str,
    message: str,
    fields: list[tuple[str, str]] | None = None,
    url: str | None = None,
    payload: dict | None = None,
    timeout: float = 8.0,
) -> bool:
    """Best effort delivery. Never raises: alerting must not break monitoring."""
    fields = fields or []
    delivered = False
    if notifications.slack_webhook:
        try:
            response = httpx.post(
                notifications.slack_webhook,
                json=_slack_blocks(title, message, fields, url),
                timeout=timeout,
            )
            delivered = response.status_code < 400
            if not delivered:
                log.warning("slack webhook returned %s", response.status_code)
        except httpx.HTTPError as exc:
            log.warning("slack webhook failed: %s", exc)

    if notifications.generic_webhook:
        try:
            body = {
                "title": title,
                "message": message,
                "fields": dict(fields),
                "url": url,
                "data": payload or {},
            }
            response = httpx.post(notifications.generic_webhook, json=body, timeout=timeout)
            delivered = delivered or response.status_code < 400
        except httpx.HTTPError as exc:
            log.warning("generic webhook failed: %s", exc)
    return delivered
