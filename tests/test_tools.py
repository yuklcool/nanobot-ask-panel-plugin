from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from nanobot.agent.tools.base import ToolResult
from nanobot.agent.tools.context import RequestContext, request_context

from nanobot_ask_panel.client import AskPanelActionTimeoutError, AskPanelError
from nanobot_ask_panel.tools import (
    AskUserQuestionsTool,
    GetPanelQueueTool,
    RenderA2uiTool,
    _panel_url,
)


class FakeClient:
    def __init__(self, barrier: asyncio.Event | None = None) -> None:
        self.created: list[dict[str, Any]] = []
        self.consumed: list[str] = []
        self.cancelled: list[tuple[str, str]] = []
        self.a2ui_published: list[dict[str, Any]] = []
        self.a2ui_cancelled: list[str] = []
        self.a2ui_wait_timeouts: list[float | None] = []
        self.barrier = barrier

    async def __aenter__(self) -> FakeClient:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        return None

    async def create_form(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.created.append(payload)
        return {"id": f"form-{payload['routing']['chatId']}"}

    async def wait_until_done(self, form_id: str) -> dict[str, Any]:
        if self.barrier is not None:
            await self.barrier.wait()
        return {"status": "answered", "answers": {"form": form_id}}

    async def cancel_form(self, form_id: str, reason: str) -> None:
        self.cancelled.append((form_id, reason))

    async def consume_queue(self, chat_id: str) -> list[dict[str, Any]]:
        self.consumed.append(chat_id)
        return [{"type": "text", "text": f"from-{chat_id}"}]

    async def publish_a2ui(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.a2ui_published.append(payload)
        return {
            "id": f"a2ui-{payload['routing']['chatId']}",
            "surfaceId": payload["messages"][0]["createSurface"]["surfaceId"],
            "protocolVersion": payload["messages"][0]["version"],
            "status": "active",
        }

    async def wait_for_a2ui_action(
        self,
        record_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        self.a2ui_wait_timeouts.append(timeout_seconds)
        if self.barrier is not None:
            await self.barrier.wait()
        return {
            "id": record_id,
            "surfaceId": "offline-devices",
            "status": "actioned",
            "message": {
                "version": "v0.9.1",
                "action": {
                    "name": "inspect_devices",
                    "surfaceId": "offline-devices",
                    "sourceComponentId": "inspect",
                    "timestamp": "2026-08-27T01:00:00.000Z",
                    "context": {"road": "海八路"},
                },
            },
            "dataModel": {"version": "v0.9.1", "surfaces": {}},
        }

    async def cancel_a2ui_surface(self, record_id: str) -> None:
        self.a2ui_cancelled.append(record_id)


def test_panel_url_uses_daemon_origin_and_encodes_chat_id(monkeypatch) -> None:
    monkeypatch.setenv("ASK_PANEL_URL", "http://127.0.0.1:13391/api")

    assert _panel_url("websocket:chat/a ?") == (
        "http://127.0.0.1:13391/?chatId=websocket%3Achat%2Fa+%3F"
    )


@pytest.mark.asyncio
async def test_question_tool_maps_the_real_request_context_and_returns_answers() -> None:
    client = FakeClient()
    opened: list[str] = []

    async def open_panel(chat_id: str) -> None:
        opened.append(chat_id)

    tool = AskUserQuestionsTool(lambda: client, open_panel)
    context = RequestContext(
        channel="websocket",
        chat_id="chat-a",
        sender_id="user-a",
        session_key="websocket:chat-a",
        turn_id="turn-a",
    )

    with request_context(context):
        raw = await tool.execute(
            title="Inspection",
            questions=[{"id": "water", "label": "Water?", "type": "text"}],
        )

    payload = client.created[0]
    assert payload["routing"] == {
        "channel": "websocket",
        "chatId": "chat-a",
        "senderId": "user-a",
        "sessionKey": "websocket:chat-a",
        "turnId": "turn-a",
    }
    assert "chatId" not in tool.parameters["properties"]
    assert opened == ["chat-a"]
    assert json.loads(raw) == {
        "status": "answered",
        "answers": {"form": "form-chat-a"},
    }


@pytest.mark.asyncio
async def test_browser_open_failure_does_not_abort_the_question() -> None:
    client = FakeClient()

    async def fail_to_open(_: str) -> None:
        raise OSError("no browser")

    tool = AskUserQuestionsTool(lambda: client, fail_to_open)
    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        raw = await tool.execute(
            questions=[{"id": "value", "label": "Value?", "type": "text"}]
        )

    assert json.loads(raw)["status"] == "answered"


@pytest.mark.asyncio
async def test_two_concurrent_contexts_do_not_cross_route() -> None:
    release = asyncio.Event()
    clients: list[FakeClient] = []

    def factory() -> FakeClient:
        client = FakeClient(release)
        clients.append(client)
        return client

    tool = AskUserQuestionsTool(factory)

    async def execute(chat_id: str) -> dict[str, Any]:
        with request_context(RequestContext(channel="websocket", chat_id=chat_id)):
            raw = await tool.execute(
                questions=[{"id": "value", "label": "Value?", "type": "text"}]
            )
            return json.loads(raw)

    task_a = asyncio.create_task(execute("chat-a"))
    task_b = asyncio.create_task(execute("chat-b"))
    while len(clients) < 2 or any(not client.created for client in clients):
        await asyncio.sleep(0)
    release.set()
    results = await asyncio.gather(task_a, task_b)

    routed = {client.created[0]["routing"]["chatId"] for client in clients}
    answered = {result["answers"]["form"] for result in results}
    assert routed == {"chat-a", "chat-b"}
    assert answered == {"form-chat-a", "form-chat-b"}


@pytest.mark.asyncio
async def test_queue_tool_consumes_only_the_current_chat() -> None:
    client = FakeClient()
    tool = GetPanelQueueTool(lambda: client)

    with request_context(RequestContext(channel="websocket", chat_id="chat-b")):
        raw = await tool.execute()

    assert client.consumed == ["chat-b"]
    assert json.loads(raw)["items"][0]["text"] == "from-chat-b"


@pytest.mark.asyncio
async def test_tools_return_structured_error_without_request_context() -> None:
    result = await AskUserQuestionsTool(lambda: FakeClient()).execute(
        questions=[{"id": "value", "label": "Value?", "type": "text"}]
    )

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "active nanobot request context" in str(result)


@pytest.mark.asyncio
async def test_cancelled_turn_cancels_the_created_form() -> None:
    started = asyncio.Event()

    class BlockingClient(FakeClient):
        async def wait_until_done(self, form_id: str) -> dict[str, Any]:
            started.set()
            await asyncio.Future()
            raise AssertionError("unreachable")

    client = BlockingClient()
    tool = AskUserQuestionsTool(lambda: client)

    async def execute() -> str:
        with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
            return await tool.execute(
                questions=[{"id": "value", "label": "Value?", "type": "text"}]
            )

    task = asyncio.create_task(execute())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert client.cancelled == [("form-chat-a", "nanobot_turn_cancelled")]


@pytest.mark.asyncio
async def test_cancelled_turn_does_not_wait_indefinitely_for_cleanup(monkeypatch) -> None:
    started = asyncio.Event()

    class BlockingClient(FakeClient):
        async def wait_until_done(self, form_id: str) -> dict[str, Any]:
            started.set()
            await asyncio.Future()
            raise AssertionError("unreachable")

        async def cancel_form(self, form_id: str, reason: str) -> None:
            await asyncio.Future()

    async def immediate_timeout(awaitable: Any, timeout: float) -> Any:
        awaitable.close()
        raise TimeoutError

    monkeypatch.setattr(asyncio, "wait_for", immediate_timeout)
    tool = AskUserQuestionsTool(lambda: BlockingClient())

    async def execute() -> str:
        with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
            return await tool.execute(
                questions=[{"id": "value", "label": "Value?", "type": "text"}]
            )

    task = asyncio.create_task(execute())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_permanent_wait_failure_cancels_the_orphaned_form() -> None:
    class FailingClient(FakeClient):
        async def wait_until_done(self, form_id: str) -> dict[str, Any]:
            raise AskPanelError("invalid response")

    client = FailingClient()
    tool = AskUserQuestionsTool(lambda: client)

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(
            questions=[{"id": "value", "label": "Value?", "type": "text"}]
        )

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert client.cancelled == [("form-chat-a", "nanobot_wait_failed")]


def a2ui_messages() -> list[dict[str, Any]]:
    return [
        {
            "version": "v0.9.1",
            "createSurface": {
                "surfaceId": "offline-devices",
                "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
                "sendDataModel": True,
            },
        },
        {
            "version": "v0.9.1",
            "updateComponents": {
                "surfaceId": "offline-devices",
                "components": [
                    {"id": "root", "component": "Column", "children": ["title", "inspect"]},
                    {"id": "title", "component": "Text", "text": "12 devices offline"},
                    {
                        "id": "inspect",
                        "component": "Button",
                        "child": "inspect-label",
                        "action": {
                            "event": {
                                "name": "inspect_devices",
                                "context": {"road": "海八路"},
                            }
                        },
                    },
                    {"id": "inspect-label", "component": "Text", "text": "Inspect"},
                ],
            },
        },
    ]


def all_basic_component_messages() -> list[dict[str, Any]]:
    components = [
        {"id": "root", "component": "Card", "child": "layout"},
        {
            "id": "layout",
            "component": "Column",
            "children": [
                "text",
                "image",
                "icon",
                "video",
                "audio",
                "row",
                "list",
                "tabs",
                "modal",
                "divider",
                "button",
                "text-field",
                "checkbox",
                "choice",
                "slider",
                "date-time",
            ],
            "justify": "spaceBetween",
            "align": "stretch",
        },
        {
            "id": "text",
            "component": "Text",
            "text": "Device details",
            "variant": "h3",
            "weight": 1,
            "accessibility": {"label": "Device details"},
        },
        {
            "id": "image",
            "component": "Image",
            "url": {"path": "/imageUrl"},
            "description": "Device image",
            "fit": "contain",
        },
        {"id": "icon", "component": "Icon", "name": "info"},
        {
            "id": "video",
            "component": "Video",
            "url": {"call": "deviceVideoUrl", "args": {}, "returnType": "string"},
        },
        {
            "id": "audio",
            "component": "AudioPlayer",
            "url": "https://example.test/alarm.mp3",
            "description": "Alarm recording",
        },
        {"id": "row", "component": "Row", "children": [], "justify": "center"},
        {
            "id": "list",
            "component": "List",
            "children": [],
            "direction": "vertical",
            "listStyle": "unordered",
        },
        {"id": "tabs", "component": "Tabs", "tabs": [{"title": "Details", "child": "text"}]},
        {"id": "modal", "component": "Modal", "trigger": "button", "content": "text"},
        {"id": "divider", "component": "Divider", "axis": "horizontal"},
        {
            "id": "button",
            "component": "Button",
            "child": "button-label",
            "variant": "primary",
            "action": {"event": {"name": "confirm", "context": {"deviceId": "42"}}},
        },
        {"id": "button-label", "component": "Text", "text": "Confirm"},
        {
            "id": "text-field",
            "component": "TextField",
            "label": "Comment",
            "value": {"path": "/comment"},
            "variant": "longText",
            "checks": [{"condition": {"path": "/commentValid"}, "message": "Required"}],
            "isValid": True,
            "validationErrors": [],
        },
        {
            "id": "checkbox",
            "component": "CheckBox",
            "label": "Include history",
            "value": {"path": "/includeHistory"},
        },
        {
            "id": "choice",
            "component": "ChoicePicker",
            "label": "Priority",
            "options": [
                {"label": "Normal", "value": "normal"},
                {"label": "Urgent", "value": "urgent"},
            ],
            "value": ["normal"],
            "variant": "mutuallyExclusive",
            "displayStyle": "chips",
            "filterable": True,
        },
        {"id": "slider", "component": "Slider", "label": "Limit", "min": 0, "max": 10, "value": 5},
        {
            "id": "date-time",
            "component": "DateTimeInput",
            "label": "Schedule",
            "value": "",
            "enableDate": True,
            "enableTime": True,
        },
    ]
    return [
        {
            "version": "v0.9.1",
            "createSurface": {
                "surfaceId": "all-basic-components",
                "catalogId": "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
                "sendDataModel": True,
            },
        },
        {
            "version": "v0.9.1",
            "updateComponents": {
                "surfaceId": "all-basic-components",
                "components": components,
            },
        },
    ]


def component_by_id(messages: list[dict[str, Any]], component_id: str) -> dict[str, Any]:
    components = messages[1]["updateComponents"]["components"]
    return next(component for component in components if component["id"] == component_id)


@pytest.mark.asyncio
async def test_a2ui_tool_routes_protocol_messages_and_returns_structured_action() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)

    with request_context(RequestContext(channel="websocket", chat_id="chat-a", turn_id="turn-a")):
        raw = await tool.execute(messages=a2ui_messages(), wait_for_action=True)

    assert "chatId" not in tool.parameters["properties"]
    assert "previous interaction history remains visible" in (
        tool.parameters["properties"]["replace"]["description"]
    )
    assert client.a2ui_published[0]["routing"]["chatId"] == "chat-a"
    assert client.a2ui_published[0]["routing"]["turnId"] == "turn-a"
    assert client.a2ui_published[0]["source"]["tool"] == "render_a2ui"
    assert client.a2ui_wait_timeouts == [None]
    assert json.loads(raw) == {
        "status": "actioned",
        "surfaceId": "offline-devices",
        "action": {
            "name": "inspect_devices",
            "surfaceId": "offline-devices",
            "sourceComponentId": "inspect",
            "timestamp": "2026-08-27T01:00:00.000Z",
            "context": {"road": "海八路"},
        },
        "dataModel": {"version": "v0.9.1", "surfaces": {}},
    }


@pytest.mark.asyncio
async def test_a2ui_tool_accepts_all_basic_catalog_components() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(
            messages=all_basic_component_messages(),
            wait_for_action=False,
        )

    assert not isinstance(result, ToolResult)
    assert len(client.a2ui_published) == 1
    component_schemas = tool.parameters["properties"]["messages"]["items"]["oneOf"][1][
        "properties"
    ]["updateComponents"]["properties"]["components"]["items"]["oneOf"]
    assert {schema["properties"]["component"]["const"] for schema in component_schemas} == {
        "AudioPlayer",
        "Button",
        "Card",
        "CheckBox",
        "ChoicePicker",
        "Column",
        "DateTimeInput",
        "Divider",
        "Icon",
        "Image",
        "List",
        "Modal",
        "Row",
        "Slider",
        "Tabs",
        "Text",
        "TextField",
        "Video",
    }
    assert all(schema["additionalProperties"] is False for schema in component_schemas)


@pytest.mark.parametrize(
    ("component_id", "required_property"),
    [
        ("audio", "url"),
        ("button", "action"),
        ("root", "child"),
        ("checkbox", "label"),
        ("choice", "options"),
        ("layout", "children"),
        ("date-time", "value"),
        ("icon", "name"),
        ("image", "url"),
        ("list", "children"),
        ("modal", "content"),
        ("row", "children"),
        ("slider", "max"),
        ("tabs", "tabs"),
        ("text", "text"),
        ("text-field", "label"),
        ("video", "url"),
    ],
)
@pytest.mark.asyncio
async def test_a2ui_tool_rejects_missing_component_properties_before_publish(
    component_id: str,
    required_property: str,
) -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = all_basic_component_messages()
    component_by_id(messages, component_id).pop(required_property)

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=False)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert client.a2ui_published == []


@pytest.mark.parametrize(
    ("component_id", "property_name", "invalid_value"),
    [
        ("text", "variant", "headline"),
        ("image", "fit", "crop"),
        ("icon", "name", "unknownIcon"),
        ("choice", "filterable", "yes"),
        ("video", "url", {"call": "deviceVideoUrl", "returnType": "string"}),
    ],
)
@pytest.mark.asyncio
async def test_a2ui_tool_rejects_invalid_component_values_before_publish(
    component_id: str,
    property_name: str,
    invalid_value: Any,
) -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = all_basic_component_messages()
    component_by_id(messages, component_id)[property_name] = invalid_value

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=False)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_a2ui_tool_rejects_unknown_component_property_before_publish() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = all_basic_component_messages()
    component_by_id(messages, "text")["color"] = "red"

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=False)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert client.a2ui_published == []


@pytest.mark.parametrize(
    ("component_id", "property_name"),
    [
        ("root", "child"),
        ("layout", "children"),
        ("tabs", "tabs"),
        ("modal", "content"),
    ],
)
@pytest.mark.asyncio
async def test_a2ui_tool_rejects_missing_referenced_components_before_publish(
    component_id: str,
    property_name: str,
) -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = all_basic_component_messages()
    component = component_by_id(messages, component_id)
    if property_name == "children":
        component[property_name][0] = "missing-component"
    elif property_name == "tabs":
        component[property_name][0]["child"] = "missing-component"
    else:
        component[property_name] = "missing-component"

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=False)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "references missing component" in str(result)
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_a2ui_tool_rejects_non_label_button_child_before_publish() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = all_basic_component_messages()
    component_by_id(messages, "button")["child"] = "divider"

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=False)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "must reference a Text or Icon component" in str(result)
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_display_only_a2ui_returns_without_waiting() -> None:
    class NoWaitClient(FakeClient):
        async def wait_for_a2ui_action(
            self,
            record_id: str,
            *,
            timeout_seconds: float | None = None,
        ) -> dict[str, Any]:
            raise AssertionError(f"must not wait for {record_id}")

    client = NoWaitClient()
    tool = RenderA2uiTool(lambda: client)
    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        raw = await tool.execute(messages=a2ui_messages(), wait_for_action=False)

    assert json.loads(raw) == {
        "status": "rendered",
        "surfaceId": "offline-devices",
        "protocolVersion": "v0.9.1",
    }


@pytest.mark.asyncio
async def test_a2ui_tool_rejects_button_text_before_publish() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = a2ui_messages()
    messages[1]["updateComponents"]["components"][2] = {
        "id": "inspect",
        "component": "Button",
        "text": "Inspect",
        "action": {"name": "inspect_devices"},
    }

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=True)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "separate Text child" in str(result)
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_a2ui_tool_rejects_flat_button_action_before_publish() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = a2ui_messages()
    messages[1]["updateComponents"]["components"][2]["action"] = {
        "name": "inspect_devices"
    }

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=True)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "exactly one of event or functionCall" in str(result)
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_a2ui_tool_rejects_missing_button_child_component_before_publish() -> None:
    client = FakeClient()
    tool = RenderA2uiTool(lambda: client)
    messages = a2ui_messages()
    messages[1]["updateComponents"]["components"][2]["child"] = "missing-label"

    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        result = await tool.execute(messages=messages, wait_for_action=True)

    assert isinstance(result, ToolResult)
    assert result.is_error is True
    assert "references missing component" in str(result)
    assert client.a2ui_published == []


@pytest.mark.asyncio
async def test_cancelled_a2ui_wait_cleans_up_the_surface() -> None:
    started = asyncio.Event()

    class BlockingA2uiClient(FakeClient):
        async def wait_for_a2ui_action(
            self,
            record_id: str,
            *,
            timeout_seconds: float | None = None,
        ) -> dict[str, Any]:
            started.set()
            await asyncio.Future()
            raise AssertionError("unreachable")

    client = BlockingA2uiClient()
    tool = RenderA2uiTool(lambda: client)

    async def execute() -> str:
        with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
            return await tool.execute(messages=a2ui_messages(), wait_for_action=True)

    task = asyncio.create_task(execute())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert client.a2ui_cancelled == ["a2ui-chat-a"]


@pytest.mark.asyncio
async def test_a2ui_action_timeout_cancels_surface_and_resumes_nanobot() -> None:
    class TimedOutClient(FakeClient):
        async def wait_for_a2ui_action(
            self,
            record_id: str,
            *,
            timeout_seconds: float | None = None,
        ) -> dict[str, Any]:
            self.a2ui_wait_timeouts.append(timeout_seconds)
            raise AskPanelActionTimeoutError(float(timeout_seconds or 300))

    client = TimedOutClient()
    tool = RenderA2uiTool(lambda: client)
    with request_context(RequestContext(channel="websocket", chat_id="chat-a")):
        raw = await tool.execute(
            messages=a2ui_messages(),
            wait_for_action=True,
            action_timeout_seconds=30,
        )

    assert client.a2ui_wait_timeouts == [30]
    assert client.a2ui_cancelled == ["a2ui-chat-a"]
    assert json.loads(raw) == {
        "status": "timed_out",
        "surfaceId": "offline-devices",
        "timeoutSeconds": 30.0,
    }
