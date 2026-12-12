"""Bounded HTTPS reads on an explicit endpoint allowlist; pooled local clients."""

from __future__ import annotations

import re
import time
import urllib.request
from urllib.parse import urlsplit

import httpx
from vmware_policy.pool import SessionPool

from vmware_network_insight.config import AppConfig


class NetworkInsightError(ValueError):
    """Authored teaching error; response/transport bodies are never interpolated."""


ALLOWED = {
    ("GET", "/api/ni/info/version"),
    ("POST", "/api/ni/search/ql"),
    ("GET", "/api/ni/entities/flows"),
    ("GET", "/api/ni/entities/problems"),
    ("GET", "/api/ni/groups/applications"),
}
DETAIL = re.compile(
    r"^/api/ni/(?:entities/(?:flows|problems)/[A-Za-z0-9:_-]{1,200}|groups/applications/[A-Za-z0-9:_-]{1,200}(?:/flow-summary)?)$"
)
MAX_BYTES = 2 * 1024 * 1024


class NetworkInsightClient:
    def __init__(self, target, token: str, *, transport=None):
        self._token = token
        mounts = None
        if transport is None and urllib.request.proxy_bypass(urlsplit(target.origin).hostname):
            mounts = {target.origin: httpx.HTTPTransport(verify=target.verify_ssl, trust_env=True)}
        self._http = httpx.Client(
            base_url=target.origin,
            verify=target.verify_ssl,
            timeout=30,
            follow_redirects=False,
            transport=transport,
            mounts=mounts,
        )
        self._failures = 0
        self._blocked_until = 0.0
        self.closed = False

    def close(self):
        self.closed = True
        self._http.close()
        self._token = ""

    def request(self, method: str, path: str, *, params=None, body=None):
        if (method, path) not in ALLOWED and not (method == "GET" and DETAIL.fullmatch(path)):
            raise NetworkInsightError("Operation outside the reviewed read-only API contract.")
        if self.closed:
            raise NetworkInsightError("Client closed; open a new connection.")
        if time.monotonic() < self._blocked_until:
            raise NetworkInsightError(
                "Read circuit temporarily open after repeated failures; retry after 30 seconds."
            )
        for attempt in range(2):
            try:
                with self._http.stream(
                    method,
                    path,
                    params=params,
                    json=body,
                    headers={"Authorization": "NetworkInsight " + self._token},
                ) as response:
                    status = response.status_code
                    if status in {502, 503, 504}:
                        if attempt == 0:
                            time.sleep(2)
                            continue
                        raise NetworkInsightError(
                            "Gateway read failed after a bounded retry; verify service availability."
                        )
                    if status >= 300:
                        remedies = {
                            401: "Token expired or invalid; renew the selected target token externally and restart the server.",
                            403: "Account lacks permission; request the required read privileges.",
                            404: "Object or endpoint unavailable; rediscover its exact ID and verify API compatibility.",
                            429: "Rate limited; stop and retry later.",
                        }
                        raise NetworkInsightError(
                            remedies.get(
                                status,
                                "Network Insight rejected the request; verify API version and arguments.",
                            )
                        )
                    size = 0
                    chunks = []
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > MAX_BYTES:
                            raise NetworkInsightError(
                                "Response exceeds 2 MiB; narrow query/window before retrying."
                            )
                        chunks.append(chunk)
                    import json

                    try:
                        data = json.loads(b"".join(chunks))
                    except (ValueError, UnicodeError, RecursionError):
                        raise NetworkInsightError(
                            "Invalid JSON response; verify the endpoint/API contract."
                        ) from None
                    if not isinstance(data, dict) or "error" in data or "code" in data:
                        raise NetworkInsightError(
                            "Unexpected or error response; coverage remains unknown."
                        )
                    self._failures = 0

                    def redact(v):
                        if isinstance(v, str):
                            return v.replace(self._token, "[REDACTED]")
                        if isinstance(v, list):
                            return [redact(x) for x in v]
                        if isinstance(v, dict):
                            return {redact(k): redact(x) for k, x in v.items()}
                        return v

                    return redact(data)
            except httpx.TransportError:
                if attempt == 0:
                    time.sleep(2)
                    continue
                self._failures += 1
                if self._failures >= 3:
                    self._blocked_until = time.monotonic() + 30
                raise NetworkInsightError(
                    "Network/TLS read failed; verify reachability and CA trust. No data established."
                ) from None
            except NetworkInsightError:
                self._failures += 1
                if self._failures >= 3:
                    self._blocked_until = time.monotonic() + 30
                raise


class ConnectionManager:
    def __init__(self, config: AppConfig):
        self._config = config
        self._pool = SessionPool(
            "vmware-network-insight",
            create=self._create,
            is_alive=lambda c: not c.closed,
            close=lambda c: c.close(),
        )

    def _create(self, name):
        return NetworkInsightClient(self._config.targets[name], self._config.token(name))

    def connect(self, target=None):
        return self._pool.get(self._config.resolve(target))

    def disconnect_all(self):
        self._pool.close_all()
