"""Shared bounded HTTP client. Destinations are resolved from server configuration only."""

import asyncio
import json

import httpx

from agent import VERSION
from agent.core import Problem


class JsonHTTP:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self.transport = transport

    async def request(
        self,
        url: str,
        *,
        data=None,
        params=None,
        token: str = "",
        extra_headers: dict[str, str] | None = None,
        deadline=12,
        max_bytes=512_000,
        service="source",
    ):
        headers = {
            "User-Agent": f"Redouane-Agent/{VERSION} (local interactive research client) httpx",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        if extra_headers:
            headers.update(extra_headers)
        try:
            async with (
                asyncio.timeout(deadline),
                httpx.AsyncClient(
                    timeout=deadline, follow_redirects=False, trust_env=False, transport=self.transport
                ) as client,
            ):
                async with client.stream(
                    "GET" if data is None else "POST", url, params=params, json=data, headers=headers
                ) as result:
                    if result.status_code in (401, 403):
                        raise Problem(service + "_auth", 502)
                    if result.status_code == 404:
                        raise Problem(service + "_not_found", 502)
                    if result.status_code in (402, 429):
                        raise Problem(service + "_rate", 429)
                    if not 200 <= result.status_code < 300:
                        raise Problem(service + "_error", 502)
                    body = bytearray()
                    async for chunk in result.aiter_bytes(16384):
                        if len(body) + len(chunk) > max_bytes:
                            raise Problem(service + "_large", 502)
                        body.extend(chunk)
                    return json.loads(body)
        except (TimeoutError, httpx.TimeoutException) as e:
            raise Problem(service + "_timeout", 504) from e
        except (httpx.HTTPError, UnicodeError) as e:
            raise Problem(service + "_unavailable", 502) from e
        except (ValueError, RecursionError) as e:
            raise Problem(service + "_invalid", 502) from e

    async def stream_lines(
        self,
        url: str,
        *,
        data=None,
        token: str = "",
        extra_headers: dict[str, str] | None = None,
        deadline=60,
        service="model",
    ):
        """Yields decoded non-empty lines from an SSE or NDJSON streaming response."""
        headers = {
            "User-Agent": f"Redouane-Agent/{VERSION} (local interactive research client) httpx",
            "Accept": "text/event-stream, application/x-ndjson, application/json",
            "Accept-Encoding": "identity",
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        if extra_headers:
            headers.update(extra_headers)
        try:
            async with (
                asyncio.timeout(deadline),
                httpx.AsyncClient(
                    timeout=deadline, follow_redirects=False, trust_env=False, transport=self.transport
                ) as client,
            ):
                async with client.stream("POST", url, json=data, headers=headers) as result:
                    if result.status_code in (401, 403):
                        raise Problem(service + "_auth", 502)
                    if result.status_code == 404:
                        raise Problem(service + "_not_found", 502)
                    if result.status_code in (402, 429):
                        raise Problem(service + "_rate", 429)
                    if not 200 <= result.status_code < 300:
                        raise Problem(service + "_error", 502)
                    async for line in result.aiter_lines():
                        if line:
                            yield line
        except (TimeoutError, httpx.TimeoutException) as e:
            raise Problem(service + "_timeout", 504) from e
        except (httpx.HTTPError, UnicodeError) as e:
            raise Problem(service + "_unavailable", 502) from e
