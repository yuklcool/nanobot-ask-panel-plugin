"""Async client for the AskPanel Interaction Daemon."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx


class AskPanelError(RuntimeError):
    """A permanent or exhausted AskPanel request failure."""


class AskPanelHTTPError(AskPanelError):
    """An AskPanel HTTP error with a status code usable for retry decisions."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"AskPanel request failed with HTTP {status_code}: {message}")
        self.status_code = status_code


class AskPanelTransportError(AskPanelError):
    """A transport failure usable for retry decisions without leaking httpx errors."""


class AskPanelActionTimeoutError(AskPanelError):
    """The user did not submit an A2UI action before the overall deadline."""

    def __init__(self, timeout_seconds: float) -> None:
        super().__init__(f"A2UI action timed out after {timeout_seconds:g} seconds")
        self.timeout_seconds = timeout_seconds


_RETRIABLE_WAIT_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class AskPanelSettings:
    base_url: str = "http://127.0.0.1:13391/api"
    service_token: str = ""
    long_poll_seconds: float = 25.0
    a2ui_action_timeout_seconds: float = 300.0
    retry_delay_seconds: float = 1.0
    max_retry_delay_seconds: float = 10.0

    @classmethod
    def from_env(cls) -> AskPanelSettings:
        settings = cls(
            base_url=os.getenv("ASK_PANEL_URL", cls.base_url).rstrip("/"),
            service_token=os.getenv("ASK_PANEL_SERVICE_TOKEN", ""),
            long_poll_seconds=_positive_float(
                os.getenv("ASK_PANEL_LONG_POLL_SECONDS", str(cls.long_poll_seconds)),
                "ASK_PANEL_LONG_POLL_SECONDS",
            ),
            a2ui_action_timeout_seconds=_positive_float(
                os.getenv(
                    "ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS",
                    str(cls.a2ui_action_timeout_seconds),
                ),
                "ASK_PANEL_A2UI_ACTION_TIMEOUT_SECONDS",
            ),
            retry_delay_seconds=_positive_float(
                os.getenv("ASK_PANEL_RETRY_DELAY_SECONDS", str(cls.retry_delay_seconds)),
                "ASK_PANEL_RETRY_DELAY_SECONDS",
            ),
            max_retry_delay_seconds=_positive_float(
                os.getenv("ASK_PANEL_MAX_RETRY_DELAY_SECONDS", str(cls.max_retry_delay_seconds)),
                "ASK_PANEL_MAX_RETRY_DELAY_SECONDS",
            ),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("ASK_PANEL_URL must be an absolute http(s) URL")
        if self.max_retry_delay_seconds < self.retry_delay_seconds:
            raise ValueError(
                "ASK_PANEL_MAX_RETRY_DELAY_SECONDS must be greater than or equal to "
                "ASK_PANEL_RETRY_DELAY_SECONDS"
            )


def _positive_float(value: str, name: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive number")
    return parsed


class AskPanelClient:
    """One workflow-scoped HTTP client."""

    def __init__(
        self,
        settings: AskPanelSettings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or AskPanelSettings.from_env()
        self.settings.validate()
        headers = {}
        if self.settings.service_token:
            headers["Authorization"] = f"Bearer {self.settings.service_token}"
        self._client = httpx.AsyncClient(
            base_url=self.settings.base_url.rstrip("/") + "/",
            headers=headers,
            timeout=httpx.Timeout(
                connect=10.0,
                read=self.settings.long_poll_seconds + 10.0,
                write=30.0,
                pool=10.0,
            ),
            transport=transport,
        )

    async def __aenter__(self) -> AskPanelClient:
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def create_form(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self._request("POST", "forms", json=payload)
        result = _json_object(response)
        form_id = result.get("id")
        if not isinstance(form_id, str) or not form_id:
            raise AskPanelError("AskPanel create response did not contain a form id")
        return result

    async def wait_until_done(self, form_id: str) -> dict[str, Any]:
        return await self._wait_for_terminal(
            f"forms/{form_id}/wait",
            terminal_statuses={"answered", "cancelled", "expired"},
            entity="form",
        )

    async def publish_a2ui(self, payload: dict[str, Any]) -> dict[str, Any]:
        response = await self._request("POST", "a2ui/surfaces", json=payload)
        result = _json_object(response)
        surface_id = result.get("id")
        if not isinstance(surface_id, str) or not surface_id:
            raise AskPanelError("AskPanel A2UI response did not contain a record id")
        return result

    async def wait_for_a2ui_action(
        self,
        record_id: str,
        *,
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        overall_timeout = (
            self.settings.a2ui_action_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        if isinstance(overall_timeout, bool) or not isinstance(overall_timeout, (int, float)):
            raise ValueError("action_timeout_seconds must be a positive number")
        if overall_timeout <= 0:
            raise ValueError("action_timeout_seconds must be a positive number")
        try:
            return await asyncio.wait_for(
                self._wait_for_terminal(
                    f"a2ui/surfaces/{record_id}/wait",
                    terminal_statuses={"actioned", "cancelled", "deleted"},
                    entity="A2UI surface",
                ),
                timeout=float(overall_timeout),
            )
        except TimeoutError as exc:
            raise AskPanelActionTimeoutError(float(overall_timeout)) from exc

    async def cancel_a2ui_surface(self, record_id: str) -> None:
        try:
            await self._request("POST", f"a2ui/surfaces/{record_id}/cancel")
        except (AskPanelError, httpx.HTTPError):
            return

    async def _wait_for_terminal(
        self,
        path: str,
        *,
        terminal_statuses: set[str],
        entity: str,
    ) -> dict[str, Any]:
        delay = self.settings.retry_delay_seconds
        while True:
            try:
                response = await self._request(
                    "GET",
                    path,
                    params={"timeout": self.settings.long_poll_seconds},
                )
            except AskPanelTransportError:
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.settings.max_retry_delay_seconds)
                continue
            except AskPanelHTTPError as exc:
                if exc.status_code not in _RETRIABLE_WAIT_STATUS_CODES:
                    raise
                await asyncio.sleep(delay)
                delay = min(delay * 2, self.settings.max_retry_delay_seconds)
                continue

            delay = self.settings.retry_delay_seconds
            if response.status_code == 204:
                await asyncio.sleep(0.1)
                continue
            result = _json_object(response)
            status = result.get("status")
            if status in terminal_statuses:
                return result
            raise AskPanelError(f"AskPanel returned unexpected {entity} status: {status!r}")

    async def cancel_form(self, form_id: str, reason: str) -> None:
        try:
            await self._request(
                "POST",
                f"forms/{form_id}/cancel",
                json={"reason": reason},
            )
        except (AskPanelError, httpx.HTTPError):
            return

    async def consume_queue(self, chat_id: str) -> list[dict[str, Any]]:
        response = await self._request("POST", "queue/consume", json={"chatId": chat_id})
        result = _json_object(response)
        items = result.get("items")
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise AskPanelError("AskPanel queue response did not contain an item list")
        return items

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            response = await self._client.request(method, path, **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            message = _error_message(exc.response)
            raise AskPanelHTTPError(exc.response.status_code, message) from exc
        except httpx.TransportError as exc:
            raise AskPanelTransportError(f"AskPanel transport failed: {exc}") from exc


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        value = response.json()
    except ValueError as exc:
        raise AskPanelError("AskPanel returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise AskPanelError("AskPanel returned a non-object JSON response")
    return value


def _error_message(response: httpx.Response) -> str:
    try:
        value = response.json()
    except ValueError:
        return response.text[:500] or "request rejected"
    if isinstance(value, dict):
        error = value.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return error["message"]
    return response.text[:500] or "request rejected"
