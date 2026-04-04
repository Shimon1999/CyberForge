import time
from dataclasses import dataclass

import httpx


@dataclass
class ProbeResult:
    method: str
    url: str
    request_body: dict | None
    status_code: int
    response_body: str
    response_headers: dict
    elapsed_ms: float

    def to_log(self) -> dict:
        return {
            "method": self.method,
            "url": self.url,
            "request_body": self.request_body,
            "status_code": self.status_code,
            "response_body": self.response_body[:2000],  # cap at 2KB
        }


class HTTPProbe:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._history: list[ProbeResult] = []

    @property
    def history(self) -> list[ProbeResult]:
        return list(self._history)

    async def get(self, url: str, headers: dict | None = None) -> ProbeResult:
        return await self._request("GET", url, headers=headers)

    async def post(self, url: str, json: dict | None = None, headers: dict | None = None) -> ProbeResult:
        return await self._request("POST", url, json=json, headers=headers)

    async def patch(self, url: str, json: dict | None = None, headers: dict | None = None) -> ProbeResult:
        return await self._request("PATCH", url, json=json, headers=headers)

    async def _request(
        self,
        method: str,
        url: str,
        json: dict | None = None,
        headers: dict | None = None,
    ) -> ProbeResult:
        kwargs: dict = {"headers": headers or {}, "timeout": 10.0}
        if self._transport:
            kwargs["transport"] = self._transport

        t0 = time.monotonic()
        async with httpx.AsyncClient(**kwargs) as client:
            r = await client.request(method, url, json=json)
        elapsed = (time.monotonic() - t0) * 1000

        result = ProbeResult(
            method=method,
            url=str(r.url),
            request_body=json,
            status_code=r.status_code,
            response_body=r.text,
            response_headers=dict(r.headers),
            elapsed_ms=elapsed,
        )
        self._history.append(result)
        return result
