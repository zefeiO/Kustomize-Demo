from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from redis.sentinel import Sentinel


class SetRequest(BaseModel):
    key: str
    value: str


app = FastAPI(title="kind-demo-redis-sentinel")


def _env(name: str, default: Optional[str] = None) -> str:
    value = os.getenv(name, default)
    if value is None or value == "":
        raise RuntimeError(f"Missing required env var: {name}")
    return value


def _get_sentinel() -> Sentinel:
    host = _env("REDIS_SENTINEL_HOST", "redis-redis-sentinel")
    port = int(_env("REDIS_SENTINEL_PORT", "26379"))
    timeout = float(_env("REDIS_SOCKET_TIMEOUT", "2.0"))
    return Sentinel([(host, port)], socket_timeout=timeout)


def _get_redis():
    service_name = _env("REDIS_MASTER_NAME", "mymaster")
    sentinel = _get_sentinel()
    return sentinel.master_for(service_name, socket_timeout=2.0, decode_responses=True)


@app.get("/healthz")
def healthz():
    try:
        r = _get_redis()
        r.ping()
        return {"status": "ok"}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/set")
def set_value(body: SetRequest):
    r = _get_redis()
    r.set(body.key, body.value)
    return {"ok": True}


@app.get("/get/{key}")
def get_value(key: str):
    r = _get_redis()
    value = r.get(key)
    if value is None:
        raise HTTPException(status_code=404, detail="key not found")
    return {"key": key, "value": value}
