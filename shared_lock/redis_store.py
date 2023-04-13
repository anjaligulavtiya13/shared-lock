from datetime import datetime, timezone

from redis import Redis


RELEASE_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""

LOOKUP_SCRIPT = """
local ttl = redis.call('PTTL', KEYS[1])
if ttl <= 0 then
    return nil
end
local now = redis.call('TIME')
return {now[1], now[2], ttl}
"""


class RedisStore:
    def __init__(self, client: Redis, namespace: str):
        self.client = client
        self.prefix = f"shared-lock:{len(namespace)}:{namespace}:"
        self._release = client.register_script(RELEASE_SCRIPT)
        self._lookup = client.register_script(LOOKUP_SCRIPT)

    def key(self, resource: str) -> str:
        return self.prefix + resource

    def ping(self) -> bool:
        return bool(self.client.ping())

    def reserve(self, resource: str, token: str, ttl_seconds: int) -> bool:
        return bool(self.client.set(self.key(resource), token, nx=True, ex=ttl_seconds))

    def release(self, resource: str, token: str) -> bool:
        return bool(self._release(keys=[self.key(resource)], args=[token]))

    def lookup(self, resource: str) -> datetime | None:
        result = self._lookup(keys=[self.key(resource)])
        if result is None:
            return None
        seconds, microseconds, ttl_ms = map(int, result)
        expiry = seconds + microseconds / 1_000_000 + ttl_ms / 1_000
        return datetime.fromtimestamp(expiry, tz=timezone.utc)
