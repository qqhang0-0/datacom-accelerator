from __future__ import annotations

from enum import StrEnum
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class KudosStatus(StrEnum):
    PENDING = "PENDING"
    VERIFYING = "VERIFYING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class KudosCreateRequest_V2_0(BaseModel):
    """POST /api/kudos 入站载荷（服务端生成 kudos_id / status / created_at）。"""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    sender_id: UUID
    receiver_id: UUID
    message: str = Field(min_length=10, max_length=500)

    @model_validator(mode="after")
    def _guard_sender_not_receiver(self) -> Self:
        if self.sender_id == self.receiver_id:
            raise ValueError("Sender and receiver cannot be the same individual.")
        return self


class KudosRecordSchema_V2_0(BaseModel):
    """SRS V2.0 静态数据契约 — KudosRecordSchema_V2.0"""

    model_config = ConfigDict(
        title="KudosRecordSchema_V2.0",
        str_strip_whitespace=True,
        extra="forbid",
    )

    kudos_id: UUID = Field(description="全局唯一业务流水号，由后端通过 UUIDv4 算法生成")
    sender_id: UUID = Field(description="发送点赞的员工唯一识别码")
    receiver_id: UUID = Field(description="接收点赞的员工唯一识别码")
    message: str = Field(
        min_length=10,
        max_length=500,
        description="致谢核心文本",
    )
    status: KudosStatus
    is_visible: bool = Field(
        default=True,
        description="软删除标志：true 为公开可见，false 为管理员拉黑隐藏（审计数据仍留存数据库）",
    )
    created_at: int = Field(description="毫秒级 Unix 时间戳")

    @model_validator(mode="after")
    def _guard_sender_not_receiver(self) -> Self:
        if self.sender_id == self.receiver_id:
            raise ValueError("Sender and receiver cannot be the same individual.")
        return self


class AdminHideRequest_V2_0(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    operator_id: UUID
    reason: str = Field(min_length=1)
