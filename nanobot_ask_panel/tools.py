"""Native nanobot tools backed by the AskPanel Interaction Daemon."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shlex
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode, urlsplit, urlunsplit

from nanobot.agent.tools import Tool, ToolResult
from nanobot.agent.tools.context import current_request_context

from .client import AskPanelClient, AskPanelError, AskPanelSettings
from .schema import ASK_USER_QUESTIONS_PARAMETERS, GET_PANEL_QUEUE_PARAMETERS

ClientFactory = Callable[[], AskPanelClient]
PanelOpener = Callable[[str], Any]

logger = logging.getLogger(__name__)


def _panel_url(chat_id: str) -> str:
    api_url = os.getenv("ASK_PANEL_URL", AskPanelSettings.base_url).rstrip("/")
    parsed = urlsplit(api_url)
    panel_path = parsed.path.removesuffix("/api") or "/"
    if not panel_path.endswith("/"):
        panel_path += "/"
    return urlunsplit(
        (parsed.scheme, parsed.netloc, panel_path, urlencode({"chatId": chat_id}), "")
    )


async def _open_panel(chat_id: str) -> None:
    raw_command = os.getenv("ASK_PANEL_BROWSER") or os.getenv("BROWSER")
    if not raw_command:
        return

    command = shlex.split(raw_command)
    if not command:
        return

    process: asyncio.subprocess.Process | None = None
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            _panel_url(chat_id),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(process.wait(), timeout=5.0)
    except (OSError, TimeoutError) as exc:
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()
        logger.warning("Could not open AskPanel in the browser: %s", exc)


def _routing_context() -> tuple[dict[str, Any] | None, ToolResult | None]:
    context = current_request_context()
    if context is None:
        return None, ToolResult.error("AskPanel requires an active nanobot request context.")
    if not context.chat_id:
        return None, ToolResult.error("The current nanobot request has no chat_id.")
    return {
        "channel": context.channel,
        "chatId": context.chat_id,
        "senderId": context.sender_id,
        "sessionKey": context.session_key,
        "turnId": context.turn_id,
    }, None


class AskUserQuestionsTool(Tool):
    """Create a browser form for the current chat and await its terminal state."""

    def __init__(
        self,
        client_factory: ClientFactory | None = None,
        panel_opener: PanelOpener | None = None,
    ) -> None:
        self._client_factory = client_factory or AskPanelClient
        self._panel_opener = panel_opener or _open_panel

    @property
    def name(self) -> str:
        return "ask_user_questions"

    @property
    def description(self) -> str:
        return (
            "Show structured questions to the current user in AskPanel and wait for their "
            "answers before continuing. Use this for decisions, clarifications, required "
            "values, dates, choices, and file uploads. The current chat is routed "
            "automatically; never ask the user for a chatId."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return ASK_USER_QUESTIONS_PARAMETERS

    async def execute(
        self,
        title: str = "",
        questions: list[dict[str, Any]] | None = None,
        **_: Any,
    ) -> str:
        routing, context_error = _routing_context()
        if context_error is not None:
            return context_error

        form_id: str | None = None
        try:
            client = self._client_factory()
            async with client:
                form = await client.create_form(
                    {
                        "routing": routing,
                        "source": {
                            "agent": "nanobot",
                            "tool": self.name,
                        },
                        "title": title,
                        "fields": questions or [],
                    }
                )
                form_id = form["id"]
                try:
                    await self._panel_opener(routing["chatId"])
                except Exception as exc:
                    logger.warning("Could not open AskPanel in the browser: %s", exc)
                try:
                    result = await client.wait_until_done(form_id)
                except asyncio.CancelledError:
                    try:
                        await asyncio.wait_for(
                            client.cancel_form(form_id, "nanobot_turn_cancelled"),
                            timeout=2.0,
                        )
                    except (TimeoutError, asyncio.CancelledError):
                        pass
                    raise
                except AskPanelError:
                    await client.cancel_form(form_id, "nanobot_wait_failed")
                    raise
        except AskPanelError as exc:
            return ToolResult.error(f"AskPanel interaction failed: {exc}")
        except ValueError as exc:
            return ToolResult.error(f"AskPanel configuration is invalid: {exc}")

        status = result.get("status")
        if status == "answered":
            payload = {"status": "answered", "answers": result.get("answers", {})}
        elif status == "cancelled":
            payload = {"status": "cancelled", "reason": result.get("reason")}
        elif status == "expired":
            payload = {"status": "expired"}
        else:
            return ToolResult.error(f"AskPanel returned an unexpected status: {status!r}")
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class GetPanelQueueTool(Tool):
    """Consume notes and attachment metadata sent from the current chat's panel."""

    def __init__(self, client_factory: ClientFactory | None = None) -> None:
        self._client_factory = client_factory or AskPanelClient

    @property
    def name(self) -> str:
        return "get_panel_queue"

    @property
    def description(self) -> str:
        return (
            "Consume notes, screenshots, and files the current user sent from AskPanel's "
            "Send area. Results are isolated to the current chat and each item is returned "
            "only once. Call this when the user says they sent something through the panel."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return GET_PANEL_QUEUE_PARAMETERS

    async def execute(self, **_: Any) -> str:
        routing, context_error = _routing_context()
        if context_error is not None:
            return context_error

        try:
            async with self._client_factory() as client:
                items = await client.consume_queue(routing["chatId"])
        except AskPanelError as exc:
            return ToolResult.error(f"AskPanel queue request failed: {exc}")
        except ValueError as exc:
            return ToolResult.error(f"AskPanel configuration is invalid: {exc}")

        return json.dumps(
            {"status": "items" if items else "empty", "items": items},
            ensure_ascii=False,
            separators=(",", ":"),
        )
