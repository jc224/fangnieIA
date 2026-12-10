"""Videos imported from the phone: the file itself is checked, never the request."""

import struct
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import events, storage
from app.core.errors import InvalidVideo, PostNotEditable, PostNotFound, UnsupportedPlatform
from app.db import tenant_session
from app.models import MediaAsset, SocialPost
from app.models.social import EDITABLE_STATUSES

# Video brands of an ISO media file; HEIC pictures and audio files use others.
MP4_BRANDS = {
    b"isom",
    b"iso2",
    b"iso4",
    b"iso5",
    b"iso6",
    b"mp41",
    b"mp42",
    b"avc1",
    b"hvc1",
    b"M4V ",
    b"3gp4",
    b"3gp5",
}


def _mime(file: BinaryIO) -> str:
    header = file.read(12)
    if header[4:8] == b"ftyp":
        if header[8:12] == b"qt  ":
            return "video/quicktime"
        if header[8:12] in MP4_BRANDS:
            return "video/mp4"
    raise InvalidVideo


def _box(file: BinaryIO, name: bytes, end: int) -> int:
    """Move to the content of the box `name` found before `end`; return where it ends."""
    while file.tell() + 8 <= end:
        start = file.tell()
        size, kind = struct.unpack(">I4s", file.read(8))
        if size == 1:
            size = struct.unpack(">Q", file.read(8))[0]
        elif size == 0:
            size = end - start
        if size < file.tell() - start or start + size > end:
            break
        if kind == name:
            return int(start + size)
        file.seek(start + size)
    raise InvalidVideo


def _duration(file: BinaryIO, size: int) -> int:
    """Seconds, rounded up, read in the movie header (moov/mvhd)."""
    file.seek(0)
    _box(file, b"mvhd", _box(file, b"moov", size))
    version = file.read(4)[:1]
    layout = ">16xIQ" if version == b"\x01" else ">8xII"
    scale, length = struct.unpack(layout, file.read(struct.calcsize(layout)))
    if not scale or not length:
        raise InvalidVideo
    return int(-(-length // scale))


def inspect(path: Path) -> tuple[str, int, int]:
    """Type, size and duration; a file that is not a complete MP4 or MOV is refused."""
    size = path.stat().st_size
    try:
        with path.open("rb") as file:
            return _mime(file), size, _duration(file, size)
    except struct.error as failure:
        raise InvalidVideo from failure


async def _target(db: AsyncSession, tenant_id: UUID, post_id: UUID | None) -> SocialPost:
    """The draft that receives the video, created when none is given."""
    if post_id is None:
        post = SocialPost(
            tenant_id=tenant_id,
            platform="tiktok",
            theme="Vidéo",
            format="video",
            text="",
            text_soussou="",
            hashtags=[],
            call_to_action="",
            media_idea="",
            scheduled_at=datetime.now(UTC),
        )
        db.add(post)
        return post
    query = select(SocialPost).where(SocialPost.id == post_id).with_for_update()
    existing = await db.scalar(query)
    if existing is None:
        raise PostNotFound
    if existing.platform != "tiktok":
        raise UnsupportedPlatform
    if existing.status not in EDITABLE_STATUSES:
        raise PostNotEditable
    return existing


async def _attach(tenant_id: UUID, post_id: UUID | None, relative: str) -> SocialPost:
    mime, size, duration = inspect(storage.path(relative))
    async with tenant_session(tenant_id) as db:
        post = await _target(db, tenant_id, post_id)
        asset = MediaAsset(
            tenant_id=tenant_id,
            storage_path=relative,
            mime=mime,
            size_bytes=size,
            duration_s=duration,
        )
        db.add(asset)
        await db.flush()
        post.media_id = asset.id
        post.format = "video"
        await db.flush()
        events.record(db, tenant_id, "social_post.video_added", "social_post", post.id)
        await db.refresh(post)
    return post


async def import_video(
    tenant_id: UUID, post_id: UUID | None, chunks: AsyncIterator[bytes]
) -> SocialPost:
    """Refused once submitted: the validated video cannot be swapped."""
    max_bytes = get_settings().video_max_mb * 1024 * 1024
    relative = await storage.save_stream(tenant_id, chunks, max_bytes)
    attached = False
    try:
        post = await _attach(tenant_id, post_id, relative)
        attached = True
    finally:
        if not attached:
            storage.delete(relative)
    return post
