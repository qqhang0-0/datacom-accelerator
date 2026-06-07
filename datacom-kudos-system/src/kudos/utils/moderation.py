from __future__ import annotations

import asyncio
import re
from typing import TYPE_CHECKING

from kudos.config import DYNAMIC_SENSITIVE_WORDS_KEY
from kudos.schemas import KudosStatus

if TYPE_CHECKING:
    from kudos.schemas import KudosRecordSchema_V2_0

_SENSITIVE_WORDS_MAX = 100_000
_TOKEN_SPLIT = re.compile(r"[^\w]+", re.UNICODE)


def _sync_dfa_match(message: str, sensitive_words: frozenset[str]) -> bool:
    """CPU 密集型：模拟 DFA / HashSet 子串探测，仅允许在线程池内调用。"""
    lowered = message.lower()
    return any(word in lowered for word in sensitive_words)


async def async_dfa_moderation_task(record: KudosRecordSchema_V2_0) -> None:
    """异步合规状态机：PENDING → VERIFYING → APPROVED / REJECTED。"""
    record.status = KudosStatus.VERIFYING
    await asyncio.sleep(0)

    matched = await asyncio.to_thread(
        _sync_dfa_match,
        record.message,
        frozenset(DYNAMIC_SENSITIVE_WORDS_KEY),
    )
    if matched:
        record.status = KudosStatus.REJECTED
        record.is_visible = False
        return

    record.status = KudosStatus.APPROVED


async def async_append_sensitive_words(message: str) -> None:
    """管理员隐藏后，异步将 message 分词并入动态敏感词库。"""
    await asyncio.sleep(0)
    for raw in _TOKEN_SPLIT.split(message.lower()):
        token = raw.strip()
        if not token:
            continue
        if len(DYNAMIC_SENSITIVE_WORDS_KEY) >= _SENSITIVE_WORDS_MAX:
            break
        DYNAMIC_SENSITIVE_WORDS_KEY.add(token)
