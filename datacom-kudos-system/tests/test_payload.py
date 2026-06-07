from __future__ import annotations

import time
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from kudos import app
from kudos.config import PUBLIC_FEED_CACHE
from kudos.schemas import KudosRecordSchema_V2_0, KudosStatus

SENDER_ID = UUID("11111111-1111-4111-8111-111111111111")
RECEIVER_ID = UUID("22222222-2222-4222-8222-222222222222")
VALID_MESSAGE = "Thank you for your outstanding support on the release!"
SELF_KUDOS_GUARD_MSG = "Sender and receiver cannot be the same individual."


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def isolated_feed_cache() -> None:
    PUBLIC_FEED_CACHE.clear()
    yield
    PUBLIC_FEED_CACHE.clear()


def _valid_kudos_payload(
    *,
    sender_id: UUID = SENDER_ID,
    receiver_id: UUID = RECEIVER_ID,
    message: str = VALID_MESSAGE,
) -> dict[str, str]:
    return {
        "sender_id": str(sender_id),
        "receiver_id": str(receiver_id),
        "message": message,
    }


def _seed_record(
    *,
    is_visible: bool,
    message: str = "Seeded kudos record for feed filtering test.",
) -> KudosRecordSchema_V2_0:
    record = KudosRecordSchema_V2_0(
        kudos_id=uuid4(),
        sender_id=SENDER_ID,
        receiver_id=RECEIVER_ID,
        message=message,
        status=KudosStatus.APPROVED,
        is_visible=is_visible,
        created_at=int(time.time() * 1000),
    )
    PUBLIC_FEED_CACHE.append(record)
    return record


def test_kudos_submission_success(client: TestClient) -> None:
    response = client.post("/api/kudos", json=_valid_kudos_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == KudosStatus.PENDING
    assert body["sender_id"] == str(SENDER_ID)
    assert body["receiver_id"] == str(RECEIVER_ID)
    assert body["message"] == VALID_MESSAGE
    assert body["is_visible"] is True
    assert "kudos_id" in body
    assert "created_at" in body


def test_self_kudos_blocked(client: TestClient) -> None:
    response = client.post(
        "/api/kudos",
        json=_valid_kudos_payload(sender_id=SENDER_ID, receiver_id=SENDER_ID),
    )

    assert response.status_code == 422
    assert SELF_KUDOS_GUARD_MSG in response.text


def test_read_path_filtering_works(client: TestClient) -> None:
    hidden = _seed_record(is_visible=False, message="This hidden record must not leak to feed.")
    visible = _seed_record(is_visible=True, message="This visible record should appear in feed.")

    response = client.get("/api/kudos/feed")

    assert response.status_code == 200
    feed = response.json()
    returned_ids = {item["kudos_id"] for item in feed}

    assert str(hidden.kudos_id) not in returned_ids
    assert str(visible.kudos_id) in returned_ids
    assert all(item["is_visible"] for item in feed)
