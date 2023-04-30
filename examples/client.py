import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Lease:
    resource: str
    token: str
    expires_at: datetime


class LockAPIError(RuntimeError):
    def __init__(self, status: int | None, detail: str):
        self.status = status
        super().__init__(detail)


class LockConflict(LockAPIError):
    pass


class BookingLockClient:
    def __init__(self, base_url: str = "http://localhost:8000", timeout: float = 5):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def acquire(self, resource: str, ttl_seconds: int | None = None) -> Lease:
        payload: dict[str, Any] = {"resource": resource}
        if ttl_seconds is not None:
            payload["ttl_seconds"] = ttl_seconds
        response = self._request("POST", "/locks", payload)
        return Lease(
            resource=response["resource"],
            token=response["token"],
            expires_at=datetime.fromisoformat(response["expires_at"].replace("Z", "+00:00")),
        )

    def lookup(self, resource: str) -> dict[str, Any]:
        return self._request("GET", f"/locks/{quote(resource, safe='')}")

    def release(self, lease: Lease) -> None:
        self._request(
            "DELETE", f"/locks/{quote(lease.resource, safe='')}", {"token": lease.token}
        )

    @contextmanager
    def hold(self, resource: str, ttl_seconds: int | None = None) -> Iterator[Lease]:
        """Release on exit while preserving any exception from the booking operation."""
        lease = self.acquire(resource, ttl_seconds)
        try:
            yield lease
        except BaseException:
            try:
                self.release(lease)
            except LockAPIError:
                logger.warning("Hold cleanup failed; lease will expire", exc_info=True)
            raise
        else:
            self.release(lease)

    def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method=method,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read()
                return json.loads(body) if body else {}
        except HTTPError as error:
            try:
                detail = json.loads(error.read()).get("detail", error.reason)
            except (ValueError, AttributeError):
                detail = error.reason
            exception = LockConflict if error.code == 409 else LockAPIError
            raise exception(error.code, str(detail)) from error
        except (URLError, TimeoutError) as error:
            raise LockAPIError(None, "Cannot reach the lock service") from error
