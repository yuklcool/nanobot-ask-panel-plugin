from __future__ import annotations

import json

import httpx
import pytest

from nanobot_ask_panel.client import AskPanelClient, AskPanelError, AskPanelSettings


def settings() -> AskPanelSettings:
    return AskPanelSettings(
        base_url="http://ask-panel.test/api",
        service_token="secret",
        long_poll_seconds=1,
        retry_delay_seconds=0.001,
        max_retry_delay_seconds=0.002,
    )


@pytest.mark.asyncio
async def test_create_wait_and_consume_use_the_daemon_contract() -> None:
    waits = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal waits
        assert request.headers["authorization"] == "Bearer secret"
        if request.url.path == "/api/forms" and request.method == "POST":
            payload = json.loads(request.content)
            assert payload["routing"]["chatId"] == "chat-a"
            return httpx.Response(201, json={"id": "form-1", "status": "pending"})
        if request.url.path == "/api/forms/form-1/wait":
            waits += 1
            if waits == 1:
                return httpx.Response(204)
            return httpx.Response(
                200,
                json={"id": "form-1", "status": "answered", "answers": {"value": "yes"}},
            )
        if request.url.path == "/api/queue/consume":
            return httpx.Response(200, json={"items": [{"type": "text", "text": "hello"}]})
        return httpx.Response(404)

    async with AskPanelClient(settings(), transport=httpx.MockTransport(handler)) as client:
        form = await client.create_form({"routing": {"chatId": "chat-a"}})
        result = await client.wait_until_done(form["id"])
        items = await client.consume_queue("chat-a")

    assert result["answers"] == {"value": "yes"}
    assert items == [{"type": "text", "text": "hello"}]
    assert waits == 2


@pytest.mark.asyncio
async def test_permanent_http_errors_are_reported_without_retrying() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, json={"error": {"message": "unauthorized"}})

    async with AskPanelClient(settings(), transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AskPanelError, match="HTTP 401: unauthorized"):
            await client.wait_until_done("form-1")

    assert calls == 1


@pytest.mark.asyncio
async def test_wait_retries_transient_proxy_statuses() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"error": {"message": "restarting"}})
        return httpx.Response(200, json={"id": "form-1", "status": "expired"})

    async with AskPanelClient(settings(), transport=httpx.MockTransport(handler)) as client:
        result = await client.wait_until_done("form-1")

    assert result["status"] == "expired"
    assert calls == 2


@pytest.mark.asyncio
async def test_wait_retries_transport_failures() -> None:
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("daemon restarting", request=request)
        return httpx.Response(200, json={"id": "form-1", "status": "expired"})

    async with AskPanelClient(settings(), transport=httpx.MockTransport(handler)) as client:
        result = await client.wait_until_done("form-1")

    assert result["status"] == "expired"
    assert calls == 2


@pytest.mark.asyncio
async def test_one_shot_transport_failures_are_reported_as_ask_panel_errors() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with AskPanelClient(settings(), transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(AskPanelError, match="AskPanel transport failed: connection refused"):
            await client.create_form({"routing": {"chatId": "chat-a"}})


def test_settings_reject_invalid_urls() -> None:
    with pytest.raises(ValueError, match="absolute http"):
        AskPanelSettings(base_url="localhost:13391/api").validate()
