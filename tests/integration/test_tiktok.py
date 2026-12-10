import json
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import create_engine, text, update

from app import worker
from app.config import get_settings
from app.connectors.base import VideoPost
from app.connectors.tiktok import CHUNK_BYTES, FakeTikTok, TikTok, chunk_ranges
from app.core import publication, social_content, tiktok_publication
from app.core.errors import TikTokRefused
from app.db import tenant_session
from app.models import SocialPost
from app.schemas.social import BusinessProfile
from tests.conftest import LogIn
from tests.integration.test_publication import approve, draft, pending, stored
from tests.integration.test_social_content import FakeClaude, claude, tool_reply

__all__ = ["claude"]

API = "https://open.tiktokapis.com/v2"
LATER = timedelta(days=3)
DIRECT = {"mode": "direct", "privacy_level": "SELF_ONLY", "consent": True}
MANUAL = {"mode": "manual", "consent": True}


def box(name: bytes, content: bytes) -> bytes:
    return struct.pack(">I4s", len(content) + 8, name) + content


def video(seconds: int = 20, brand: bytes = b"isom") -> bytes:
    header = struct.pack(">4x4x4xII", 1000, seconds * 1000)
    moov = box(b"moov", box(b"mvhd", header))
    return box(b"ftyp", brand + b"0000") + box(b"mdat", b"0" * 64) + moov


class SpyTikTok:
    """Records what would reach TikTok."""

    def __init__(self) -> None:
        self.sent: list[VideoPost] = []
        self.status: tuple[str, str | None] = ("PUBLISH_COMPLETE", None)
        self.refusal = ""


@pytest.fixture
def tiktok(monkeypatch: pytest.MonkeyPatch) -> SpyTikTok:
    spy = SpyTikTok()

    async def publish_video(
        self: FakeTikTok, token: str, path: Path, mime: str, post: VideoPost
    ) -> str:
        if spy.refusal:
            raise TikTokRefused(spy.refusal)
        spy.sent.append(post)
        return "publish-1"

    async def video_status(self: FakeTikTok, token: str, publish_id: str) -> tuple[str, str | None]:
        return spy.status

    monkeypatch.setattr(FakeTikTok, "publish_video", publish_video)
    monkeypatch.setattr(FakeTikTok, "video_status", video_status)
    return spy


@pytest.fixture
async def owner(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> tuple[UUID, UUID]:
    # The fake account has a fixed identifier and belongs to a single tenant.
    with create_engine(get_settings().database_owner_url).begin() as connection:
        connection.execute(text("TRUNCATE social_account CASCADE"))
    await log_in_as(tenants[0])
    await social_content.save_profile(tenants[0], BusinessProfile(activity="Agence"))
    response = await client.post("/api/v1/social/tiktok/connect")
    url = response.json()["authorization_url"]
    await client.get(url.removeprefix(get_settings().app_base_url))
    return tenants


async def upload(client: AsyncClient, content: bytes, post_id: str = "") -> httpx.Response:
    query = f"?post_id={post_id}" if post_id else ""
    return await client.post(f"/api/v1/social/videos{query}", content=content)


async def imported(client: AsyncClient, seconds: int = 20) -> str:
    response = await upload(client, video(seconds))
    assert response.status_code == 200
    return response.json()["id"]


async def submit(client: AsyncClient, post_id: str | UUID, **choices: Any) -> httpx.Response:
    body = {"caption": "Notre nouveauté #Guinée", **DIRECT, **choices}
    return await client.post(f"/api/v1/social/posts/{post_id}/tiktok", json=body)


def stored_files(tenant_id: UUID) -> list[Path]:
    return list(Path(get_settings().data_dir, str(tenant_id)).glob("*"))


async def test_a_video_is_checked_in_its_content(
    client: AsyncClient, owner: tuple[UUID, UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    refused = [b"not a video", video(brand=b"heic"), video(seconds=0), video()[:40]]
    for content in refused:
        assert (await upload(client, content)).status_code == 400

    monkeypatch.setattr(get_settings(), "video_max_mb", 1)
    assert (await upload(client, video() + b"0" * 1024 * 1024)).status_code == 413
    assert stored_files(owner[0]) == []

    response = await upload(client, video(brand=b"qt  "))
    media = await client.get(response.json()["media_url"], headers={"Range": "bytes=0-3"})
    assert (response.json()["platform"], response.json()["format"]) == ("tiktok", "video")
    assert (media.status_code, media.headers["content-type"]) == (206, "video/quicktime")


async def test_nothing_is_sent_without_approval_then_once(
    client: AsyncClient, owner: tuple[UUID, UUID], tiktok: SpyTikTok
) -> None:
    post_id = await imported(client)

    assert (await submit(client, post_id)).json()["status"] == "pending_approval"
    await tiktok_publication.publish_due()
    await publication.publish_due()
    [request] = await pending(client)
    await worker.execute_approval_task({}, owner[0], UUID(request["id"]))
    assert request["action_type"] == "publish_tiktok"
    assert request["tiktok_options"]["privacy_level"] == "SELF_ONLY"
    assert tiktok.sent == []

    approval_id = await approve(client, owner[0], "Légende corrigée")
    await worker.execute_approval_task({}, owner[0], approval_id)
    await tiktok_publication.publish_due()
    await tiktok_publication.publish_due()

    assert [(post.caption, post.privacy_level) for post in tiktok.sent] == [
        ("Légende corrigée", "SELF_ONLY")
    ]
    assert not tiktok.sent[0].allow_comment
    assert (await stored(owner[0], UUID(post_id))).status == "published"


async def test_the_validated_content_cannot_change(
    client: AsyncClient, owner: tuple[UUID, UUID], tiktok: SpyTikTok
) -> None:
    post_id = await imported(client)
    await submit(client, post_id, scheduled_at=(datetime.now(UTC) + LATER).isoformat())
    approval_id = await approve(client, owner[0])
    url = f"/api/v1/approvals/{approval_id}"

    assert (await submit(client, post_id)).status_code == 409
    assert (await upload(client, video(), post_id)).status_code == 409
    assert (await client.patch(url, json={"text": "Autre"})).status_code == 409
    caption = f"/api/v1/social/posts/{post_id}/caption"
    assert (await client.post(caption, json={"description": "Autre"})).status_code == 409
    await tiktok_publication.publish_due()
    assert tiktok.sent == []

    async with tenant_session(owner[0]) as db:
        await db.execute(
            update(SocialPost)
            .where(SocialPost.id == UUID(post_id))
            .values(scheduled_at=datetime.now(UTC))
        )
    await tiktok_publication.publish_due()
    assert len(tiktok.sent) == 1


@pytest.mark.parametrize(
    "choices",
    [
        {"privacy_level": None},
        {"privacy_level": "PUBLIC_TO_EVERYONE"},
        {"privacy_level": "FOLLOWER_OF_CREATOR"},
        {"allow_duet": True},
        {"allow_stitch": True},
        {"disclose": True},
        {"your_brand": True},
        {"disclose": True, "branded": True},
    ],
)
async def test_choices_that_tiktok_forbids_are_refused(
    client: AsyncClient, owner: tuple[UUID, UUID], choices: dict[str, Any]
) -> None:
    response = await submit(client, await imported(client), **choices)

    assert response.status_code == 409
    assert await pending(client) == []


async def test_consent_duration_and_video_are_required(
    client: AsyncClient, owner: tuple[UUID, UUID]
) -> None:
    long_video = await imported(client, seconds=601)
    empty_draft = await draft(owner[0], LATER, "tiktok")

    assert (await submit(client, long_video)).status_code == 409
    assert (await submit(client, long_video, consent=False)).status_code == 422
    assert (await submit(client, long_video, caption="x" * 2201)).status_code == 422
    assert (await submit(client, empty_draft)).status_code == 409
    assert (await upload(client, video(), str(empty_draft))).status_code == 200
    assert (await submit(client, empty_draft)).status_code == 200
    photo = f"/api/v1/social/posts/{empty_draft}/photo"
    assert (await client.put(photo, content=b"\x89PNG\r\n\x1a\n0000")).status_code == 409


async def test_an_audited_application_may_publish_in_public(
    client: AsyncClient,
    owner: tuple[UUID, UUID],
    tiktok: SpyTikTok,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "tiktok_audited", True)
    choices = {"privacy_level": "MUTUAL_FOLLOW_FRIENDS", "disclose": True, "branded": True}

    await submit(client, await imported(client), allow_comment=True, **choices)
    await approve(client, owner[0])

    [sent] = tiktok.sent
    assert (sent.branded, sent.your_brand, sent.allow_comment) == (True, False, True)


async def test_a_manual_share_sends_nothing(
    client: AsyncClient, owner: tuple[UUID, UUID], tiktok: SpyTikTok
) -> None:
    post_id = await imported(client)
    shared = f"/api/v1/social/posts/{post_id}/shared"
    await submit(client, post_id, **MANUAL)
    assert (await client.post(shared)).status_code == 409

    await approve(client, owner[0])
    await tiktok_publication.publish_due()
    post = await stored(owner[0], UUID(post_id))
    assert (post.status, post.attempted_at, tiktok.sent) == ("scheduled", None, [])
    async with tenant_session(owner[0]) as db:
        await db.execute(update(SocialPost).values(scheduled_at=datetime.now(UTC) - LATER))
    assert [item["id"] for item in (await client.get("/api/v1/social/posts")).json()] == [post_id]

    assert (await client.post(shared)).json()["status"] == "published"
    assert (await client.post(shared)).status_code == 409


@pytest.mark.parametrize(
    ("refusal", "status", "error"),
    [
        ("spam_risk_too_many_posts", ("PUBLISH_COMPLETE", None), "spam_risk_too_many_posts"),
        ("", ("FAILED", "frame_rate_check_failed"), "frame_rate_check_failed"),
    ],
)
async def test_a_failure_is_recorded_and_not_retried(
    client: AsyncClient,
    owner: tuple[UUID, UUID],
    tiktok: SpyTikTok,
    refusal: str,
    status: tuple[str, str | None],
    error: str,
) -> None:
    tiktok.refusal, tiktok.status = refusal, status
    post_id = await imported(client)
    await submit(client, post_id)
    await approve(client, owner[0])
    tiktok.refusal = ""
    await tiktok_publication.publish_due()
    await tiktok_publication.publish_due()

    post = await stored(owner[0], UUID(post_id))
    assert (post.status, post.error) == ("failed", error)
    assert len(tiktok.sent) == (0 if refusal else 1)


async def test_another_tenant_cannot_reach_a_video(
    client: AsyncClient, owner: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    post = (await upload(client, video())).json()
    await log_in_as(owner[1])
    url = f"/api/v1/social/posts/{post['id']}"

    assert (await client.get(post["media_url"])).status_code == 404
    assert (await upload(client, video(), post["id"])).status_code == 404
    assert (await submit(client, post["id"], **MANUAL)).status_code == 404
    assert (await client.post(f"{url}/shared")).status_code == 404
    assert (await client.get("/api/v1/social/tiktok/creator")).status_code == 409
    assert stored_files(owner[1]) == []


async def test_the_caption_is_proposed_and_checked(
    client: AsyncClient, owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    post_id = await imported(client)
    invented = {"caption": "Seulement 5 000 GNF", "hashtags": ["#Guinée"]}
    valid = {"caption": "Livraison garantie", "hashtags": ["#Guinée"]}
    claude.replies = [
        tool_reply("proposer_legende", invented),
        tool_reply("proposer_legende", valid),
    ]
    url = f"/api/v1/social/posts/{post_id}/caption"

    response = await client.post(url, json={"description": "Notre boutique"})

    assert (response.json()["text"], response.json()["warnings"]) == (
        "Livraison garantie",
        ["garantie"],
    )
    assert len(claude.calls) == 2


def test_chunks_cover_the_whole_file() -> None:
    assert chunk_ranges(100) == [(0, 99)]
    assert chunk_ranges(2 * CHUNK_BYTES + 5) == [
        (0, CHUNK_BYTES - 1),
        (CHUNK_BYTES, 2 * CHUNK_BYTES + 4),
    ]


@respx.mock
async def test_tiktok_connector_follows_the_documentation(tmp_path: Path) -> None:
    ok = {"code": "ok", "message": "", "log_id": "1"}
    start = respx.post(f"{API}/post/publish/video/init/").respond(
        json={"data": {"publish_id": "p1", "upload_url": "https://upload.test/v"}, "error": ok}
    )
    sent = respx.put("https://upload.test/v").respond(201)
    respx.post(f"{API}/post/publish/status/fetch/").respond(
        json={"data": {"status": "FAILED", "fail_reason": "internal"}, "error": ok}
    )
    respx.post(f"{API}/post/publish/creator_info/query/").respond(
        json={"error": {"code": "reached_active_user_cap"}}
    )
    respx.post(f"{API}/oauth/token/").respond(
        json={"access_token": "a", "refresh_token": "r", "refresh_expires_in": 60}
    )
    file = tmp_path / "video"
    file.write_bytes(b"0123456789")
    post = VideoPost("Légende", "SELF_ONLY", True, False, False, False, False)

    assert await TikTok().publish_video("token", file, "video/mp4", post) == "p1"
    assert await TikTok().video_status("token", "p1") == ("FAILED", "internal")
    assert (await TikTok().refresh("old")).refresh_token == "r"
    with pytest.raises(TikTokRefused, match="reached_active_user_cap"):
        await TikTok().creator_info("token")

    body = json.loads(start.calls.last.request.content)
    assert body["post_info"]["disable_comment"] is False
    assert body["post_info"]["disable_duet"] is True
    assert body["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": 10,
        "chunk_size": 10,
        "total_chunk_count": 1,
    }
    assert sent.calls.last.request.headers["Content-Range"] == "bytes 0-9/10"
