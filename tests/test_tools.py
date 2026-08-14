from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from nanobot.agent.tools.base import ToolResult
from nanobot.agent.tools.context import RequestContext, request_context

from nanobot_ask_panel.client import AskPanelError
from nanobot_ask_panel.tools import AskUserQuestionsTool, GetPanelQueueTool, _panel_url


class FakeClient:
    def __init__(self, barrier: asyncio.Event | None = None) -> None:
        self.created: list[dict[str, Any]] = []
        self.consumed: list[str] = []
        self.cancelled: list[tuple[str, str]] = []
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
