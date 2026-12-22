"""Limite por janela fixa: Redis quando disponível, memória do processo caso contrário."""

from __future__ import annotations

import threading
import time
from functools import lru_cache

import redis
import structlog

from app.core.config import get_settings
from app.core.errors import RateLimited

log = structlog.get_logger()
_memory: dict[str, tuple[int, int]] = {}
_lock = threading.Lock()


@lru_cache
def _client() -> redis.Redis | None:
    url = get_settings().redis_url
    return redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) if url else None


def _count_in_memory(key: str, window: int) -> int:
    bucket = int(time.time()) // window
    with _lock:
        if len(_memory) > 10_000:
            _memory.clear()
        known, count = _memory.get(key, (bucket, 0))
        count = count + 1 if known == bucket else 1
        _memory[key] = (bucket, count)
        return count


def check_rate(name: str, identity: str, limit: int, window: int) -> None:
    if not get_settings().rate_limit_enabled:
        return
    key = f"rl:{name}:{identity}"
    client = _client()
    if client is not None:
        try:
            bucket = f"{key}:{int(time.time()) // window}"
            pipeline = client.pipeline()
            pipeline.incr(bucket)
            pipeline.expire(bucket, window)
            count = int(pipeline.execute()[0])
        except redis.RedisError as error:
            log.warning("rate_limit_fallback", error=type(error).__name__)
            count = _count_in_memory(key, window)
    else:
        count = _count_in_memory(key, window)
    if count > limit:
        retry = window - int(time.time()) % window
        raise RateLimited(f"Muitas requisições. Tente novamente em {retry} s.", headers={"Retry-After": str(retry)})


def reset_memory() -> None:
    _memory.clear()
