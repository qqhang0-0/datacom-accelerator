from __future__ import annotations

import asyncio
import json
import logging
import time
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse

from kudos.config import DYNAMIC_SENSITIVE_WORDS_KEY, PUBLIC_FEED_CACHE
from kudos.schemas import (
    AdminHideRequest_V2_0,
    KudosCreateRequest_V2_0,
    KudosRecordSchema_V2_0,
    KudosStatus,
)
from kudos.utils.moderation import async_append_sensitive_words, async_dfa_moderation_task

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Datacom Kudos System",
    version="2.0",
    description="员工互赠致谢（Kudos）系统 — SRS V2.0",
)


def _now_ms() -> int:
    return int(time.time() * 1000)


def _find_record(kudos_id: UUID) -> KudosRecordSchema_V2_0 | None:
    for item in PUBLIC_FEED_CACHE:
        if item.kudos_id == kudos_id:
            return item
    return None


def _emit_audit_log(
    *,
    operator_id: UUID,
    target_kudos_id: UUID,
    reason: str,
) -> None:
    audit_entry = {
        "timestamp": _now_ms(),
        "operator_id": str(operator_id),
        "action": "KUDOS_SOFT_DELETE",
        "target_kudos_id": str(target_kudos_id),
        "reason": reason,
    }
    logger.info("AUDIT_TRAIL %s", json.dumps(audit_entry, ensure_ascii=False))


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "datacom-kudos-system"}


@app.post("/api/kudos", response_model=KudosRecordSchema_V2_0)
async def create_kudos(payload: KudosCreateRequest_V2_0) -> KudosRecordSchema_V2_0:
    record = KudosRecordSchema_V2_0(
        kudos_id=uuid4(),
        sender_id=payload.sender_id,
        receiver_id=payload.receiver_id,
        message=payload.message,
        status=KudosStatus.PENDING,
        is_visible=True,
        created_at=_now_ms(),
    )
    PUBLIC_FEED_CACHE.append(record)
    asyncio.create_task(async_dfa_moderation_task(record))
    return record


@app.get("/api/kudos/feed", response_model=list[KudosRecordSchema_V2_0])
async def get_kudos_feed() -> list[KudosRecordSchema_V2_0]:
    snapshot = list(PUBLIC_FEED_CACHE)
    return [item for item in snapshot if item.is_visible]


@app.post("/api/admin/kudos/{kudos_id}/hide", response_model=KudosRecordSchema_V2_0)
async def hide_kudos(
    kudos_id: UUID,
    body: AdminHideRequest_V2_0,
) -> KudosRecordSchema_V2_0:
    record = _find_record(kudos_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Kudos record not found: {kudos_id}")

    record.is_visible = False
    _emit_audit_log(
        operator_id=body.operator_id,
        target_kudos_id=kudos_id,
        reason=body.reason,
    )
    asyncio.create_task(async_append_sensitive_words(record.message))
    return record


def startup_self_check() -> None:
    """启动前自检：校验内存底座与路由注册。"""
    checks: list[tuple[str, bool, str]] = [
        (
            "PUBLIC_FEED_CACHE.maxlen == 50",
            PUBLIC_FEED_CACHE.maxlen == 50,
            f"maxlen={PUBLIC_FEED_CACHE.maxlen}",
        ),
        (
            "DYNAMIC_SENSITIVE_WORDS_KEY initialized",
            len(DYNAMIC_SENSITIVE_WORDS_KEY) > 0,
            "sensitive word set is empty",
        ),
        (
            "API routes registered",
            any(getattr(route, "path", None) == "/api/kudos" for route in app.routes),
            "POST /api/kudos route missing",
        ),
    ]
    failed = [(name, detail) for name, ok, detail in checks if not ok]
    if failed:
        for name, detail in failed:
            logger.error("SELF_CHECK FAIL: %s (%s)", name, detail)
        raise SystemExit("Startup self-check failed. Run: .\\setup.ps1 then .\\run.ps1")
    logger.info(
        "SELF_CHECK OK: cache maxlen=%d, sensitive_words=%d, routes=%d",
        PUBLIC_FEED_CACHE.maxlen,
        len(DYNAMIC_SENSITIVE_WORDS_KEY),
        len(app.routes),
    )
