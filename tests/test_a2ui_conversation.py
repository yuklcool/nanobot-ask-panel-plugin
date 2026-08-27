from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from nanobot.agent.tools.context import RequestContext, request_context

from nanobot_ask_panel.tools import RenderA2uiTool

CATALOG = "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json"


def confirmation_messages() -> list[dict[str, Any]]:
    return [
        {
            "version": "v0.9.1",
            "createSurface": {
                "surfaceId": "conversation-confirmation",
                "catalogId": CATALOG,
                "sendDataModel": True,
            },
        },
        {
            "version": "v0.9.1",
            "updateComponents": {
                "surfaceId": "conversation-confirmation",
                "components": [
                    {
                        "id": "root",
                        "component": "Column",
                        "children": ["title", "continue"],
                    },
                    {"id": "title", "component": "Text", "text": "是否继续分析？"},
                    {
                        "id": "continue",
                        "component": "Button",
                        "child": "continue-label",
                        "action": {
                            "event": {
                                "name": "continue_analysis",
                                "context": {"road": "示例道路"},
                            }
                        },
                    },
                    {"id": "continue-label", "component": "Text", "text": "继续分析"},
                ],
            },
        },
    ]


class ConversationClient:
    def __init__(self) -> None:
        self.published = asyncio.Event()
        self.action: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self.publish_payload: dict[str, Any] | None = None
        self.cancelled: list[str] = []

    async def __aenter__(self) -> ConversationClient:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        return None

    async def publish_a2ui(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.publish_payload = payload
        self.published.set()
        return {
            "id": "a2ui-conversation-1",
            "surfaceId": "conversation-confirmation",
            "protocolVersion": "v0.9.1",
            "status": "active",
        }

    async def wait_for_a2ui_action(
        self,
        record_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        assert record_id == "a2ui-conversation-1"
        assert timeout_seconds == 60
        return await self.action

    async def cancel_a2ui_surface(self, record_id: str) -> None:
        self.cancelled.append(record_id)


@pytest.mark.asyncio
async def test_complete_conversation_pauses_for_click_and_returns_action_to_nanobot() -> None:
    client = ConversationClient()
    tool = RenderA2uiTool(lambda: client)
    context = RequestContext(
        channel="websocket",
        chat_id="conversation-chat",
        sender_id="operator-1",
        session_key="websocket:conversation-chat",
        turn_id="turn-1",
    )

    async def run_tool() -> str:
        with request_context(context):
            return await tool.execute(
                messages=confirmation_messages(),
                wait_for_action=True,
                action_timeout_seconds=60,
            )

    tool_task = asyncio.create_task(run_tool())
    await client.published.wait()

    assert client.publish_payload is not None
    assert client.publish_payload["routing"]["chatId"] == "conversation-chat"
    assert client.publish_payload["routing"]["turnId"] == "turn-1"
    assert tool_task.done() is False

    client.action.set_result(
        {
            "id": "a2ui-conversation-1",
            "surfaceId": "conversation-confirmation",
            "status": "actioned",
            "message": {
                "version": "v0.9.1",
                "action": {
                    "name": "continue_analysis",
                    "surfaceId": "conversation-confirmation",
                    "sourceComponentId": "continue",
                    "timestamp": "2026-08-27T05:00:00.000Z",
                    "context": {"road": "示例道路"},
                },
            },
            "dataModel": {"version": "v0.9.1", "surfaces": {}},
        }
    )

    result = json.loads(await tool_task)
    assert result["status"] == "actioned"
    assert result["action"]["name"] == "continue_analysis"
    assert result["action"]["context"] == {"road": "示例道路"}
    assert client.cancelled == []
