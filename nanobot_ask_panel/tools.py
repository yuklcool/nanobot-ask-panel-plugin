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

from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from nanobot.agent.tools import Tool, ToolResult
from nanobot.agent.tools.context import current_request_context

from .client import AskPanelActionTimeoutError, AskPanelClient, AskPanelError, AskPanelSettings
from .schema import (
    A2UI_MESSAGES_SCHEMA,
    ASK_USER_QUESTIONS_PARAMETERS,
    GET_PANEL_QUEUE_PARAMETERS,
    RENDER_A2UI_PARAMETERS,
)

ClientFactory = Callable[[], AskPanelClient]
PanelOpener = Callable[[str], Any]

logger = logging.getLogger(__name__)

_A2UI_MESSAGES_VALIDATOR = Draft202012Validator(A2UI_MESSAGES_SCHEMA)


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


def _a2ui_messages_error(
    messages: list[dict[str, Any]] | None,
    *,
    replace: bool,
) -> str | None:
    if not isinstance(messages, list) or not messages:
        return "messages must contain at least one A2UI message"

    components_by_id: dict[str, tuple[str, str, dict[str, Any]]] = {}
    for message_index, message in enumerate(messages):
        if not isinstance(message, dict):
            return f"messages[{message_index}] must be an object"
        update = message.get("updateComponents")
        if update is None:
            continue
        if not isinstance(update, dict) or not isinstance(update.get("components"), list):
            return f"messages[{message_index}].updateComponents.components must be an array"
        for component_index, component in enumerate(update["components"]):
            path = f"messages[{message_index}].updateComponents.components[{component_index}]"
            if not isinstance(component, dict):
                return f"{path} must be an object"
            component_id = component.get("id")
            component_type = component.get("component")
            if (
                isinstance(component_id, str)
                and component_id
                and isinstance(component_type, str)
            ):
                components_by_id[component_id] = (component_type, path, component)
            if component_type == "Button":
                if "text" in component:
                    return f"{path}.text is not valid for Button; use a separate Text child"
                child = component.get("child")
                if not isinstance(child, str) or not child:
                    return f"{path}.child must reference a separate Text or Icon component"
                action = component.get("action")
                if not isinstance(action, dict):
                    return f"{path}.action must contain event.name or functionCall.call"
                if set(action) == {"event"}:
                    event = action["event"]
                    if (
                        not isinstance(event, dict)
                        or not isinstance(event.get("name"), str)
                        or not event["name"]
                    ):
                        return f"{path}.action.event.name is required"
                elif set(action) == {"functionCall"}:
                    function_call = action["functionCall"]
                    if (
                        not isinstance(function_call, dict)
                        or not isinstance(function_call.get("call"), str)
                        or not function_call["call"]
                    ):
                        return f"{path}.action.functionCall.call is required"
                else:
                    return f"{path}.action must contain exactly one of event or functionCall"

    schema_error = best_match(_A2UI_MESSAGES_VALIDATOR.iter_errors(messages))
    if schema_error is not None:
        error_path = "messages"
        for part in schema_error.absolute_path:
            error_path += f"[{part}]" if isinstance(part, int) else f".{part}"
        return f"{error_path}: {schema_error.message}"

    first_message = messages[0]
    creates_surface = isinstance(first_message, dict) and "createSurface" in first_message
    if replace or creates_surface:
        component_types = {
            component_id: component_type
            for component_id, (component_type, _, _) in components_by_id.items()
        }
        references: list[tuple[str, str, str, str]] = []
        for component_id, (component_type, path, component) in components_by_id.items():
            if component_type in {"Button", "Card"}:
                references.append((f"{path}.child", component["child"], component_type, component_id))
            elif component_type == "Modal":
                for property_name in ("trigger", "content"):
                    references.append(
                        (
                            f"{path}.{property_name}",
                            component[property_name],
                            component_type,
                            component_id,
                        )
                    )
            elif component_type in {"Row", "Column", "List"}:
                children = component["children"]
                if isinstance(children, list):
                    for child_index, child in enumerate(children):
                        references.append(
                            (
                                f"{path}.children[{child_index}]",
                                child,
                                component_type,
                                component_id,
                            )
                        )
                else:
                    references.append(
                        (
                            f"{path}.children.componentId",
                            children["componentId"],
                            component_type,
                            component_id,
                        )
                    )
            elif component_type == "Tabs":
                for tab_index, tab in enumerate(component["tabs"]):
                    references.append(
                        (
                            f"{path}.tabs[{tab_index}].child",
                            tab["child"],
                            component_type,
                            component_id,
                        )
                    )

        for path, child, component_type, component_id in references:
            if child not in component_types:
                return (
                    f"{path} references missing component {child!r} "
                    f"for {component_type} {component_id!r}"
                )
            if component_type == "Button" and component_types[child] not in {"Text", "Icon"}:
                return (
                    f"{path} must reference a Text or Icon component; "
                    f"{child!r} is {component_types[child]}"
                )
    return None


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


class RenderA2uiTool(Tool):
    """Publish A2UI v0.9.1 messages and optionally wait for one user action."""

    def __init__(self, client_factory: ClientFactory | None = None) -> None:
        self._client_factory = client_factory or AskPanelClient

    @property
    def name(self) -> str:
        return "render_a2ui"

    @property
    def description(self) -> str:
        return (
            "Render a trusted A2UI v0.9.1 surface inside the current chat. Use this only when "
            "a card, structured layout, input, choice, or button materially improves the answer; "
            "ordinary explanation remains Markdown. The tool schema fully describes all 18 "
            "components in the official Basic Catalog, including layouts, media, inputs, and "
            "dynamic data bindings. Every message must target one surfaceId and use the official "
            "basic catalog. New surfaces start with createSurface. Set "
            "wait_for_action=true when a Button or form decision must return to the agent, or "
            "false for display-only UI. Interactive waits time out and cancel the Surface instead "
            "of blocking forever. A labeled Button must reference a separate Text child and its "
            "action must be {\"event\": {\"name\": \"...\"}}; never use Button.text or "
            "action.name. The current chat routing is injected automatically."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return RENDER_A2UI_PARAMETERS

    async def execute(
        self,
        messages: list[dict[str, Any]] | None = None,
        wait_for_action: bool = False,
        action_timeout_seconds: float | None = None,
        replace: bool = False,
        **_: Any,
    ) -> str:
        routing, context_error = _routing_context()
        if context_error is not None:
            return context_error
        messages_error = _a2ui_messages_error(messages, replace=bool(replace))
        if messages_error is not None:
            return ToolResult.error(f"Invalid A2UI messages: {messages_error}")

        record_id: str | None = None
        surface_id: str | None = None
        try:
            async with self._client_factory() as client:
                surface = await client.publish_a2ui(
                    {
                        "routing": routing,
                        "source": {"agent": "nanobot", "tool": self.name},
                        "messages": messages,
                        "replace": bool(replace),
                    }
                )
                record_id = surface["id"]
                surface_id = surface.get("surfaceId")
                if not wait_for_action or surface.get("status") == "deleted":
                    payload = {
                        "status": "deleted" if surface.get("status") == "deleted" else "rendered",
                        "surfaceId": surface.get("surfaceId"),
                        "protocolVersion": surface.get("protocolVersion"),
                    }
                    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

                try:
                    result = await client.wait_for_a2ui_action(
                        record_id,
                        timeout_seconds=action_timeout_seconds,
                    )
                except AskPanelActionTimeoutError as exc:
                    await client.cancel_a2ui_surface(record_id)
                    return json.dumps(
                        {
                            "status": "timed_out",
                            "surfaceId": surface_id,
                            "timeoutSeconds": exc.timeout_seconds,
                        },
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                except asyncio.CancelledError:
                    try:
                        await asyncio.wait_for(client.cancel_a2ui_surface(record_id), timeout=2.0)
                    except (TimeoutError, asyncio.CancelledError):
                        pass
                    raise
                except AskPanelError:
                    await client.cancel_a2ui_surface(record_id)
                    raise
        except AskPanelError as exc:
            return ToolResult.error(f"AskPanel A2UI interaction failed: {exc}")
        except ValueError as exc:
            return ToolResult.error(f"AskPanel configuration is invalid: {exc}")

        status = result.get("status")
        if status == "actioned":
            message = result.get("message")
            action = message.get("action") if isinstance(message, dict) else None
            payload = {
                "status": "actioned",
                "surfaceId": result.get("surfaceId"),
                "action": action or {},
            }
            if "dataModel" in result:
                payload["dataModel"] = result["dataModel"]
        elif status in {"cancelled", "deleted"}:
            payload = {"status": status, "surfaceId": result.get("surfaceId")}
        else:
            return ToolResult.error(f"AskPanel returned an unexpected A2UI status: {status!r}")
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
