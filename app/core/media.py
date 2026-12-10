"""Photos attached to the Facebook publications, and access to the stored files."""

from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core import events, storage
from app.core.errors import (
    InvalidPhoto,
    MediaNotFound,
    PostNotEditable,
    PostNotFound,
    UnsupportedPlatform,
)
from app.db import tenant_session
from app.models import MediaAsset, SocialPost
from app.models.social import EDITABLE_STATUSES

# Our own limit, small enough for a mobile connection.
MAX_PHOTO_BYTES = 4 * 1024 * 1024
SIGNATURES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}


def _mime(content: bytes) -> str:
    """The type is read in the file itself, never trusted from the request."""
    for signature, mime in SIGNATURES.items():
        if content.startswith(signature) and len(content) <= MAX_PHOTO_BYTES:
            return mime
    raise InvalidPhoto


async def attach_photo(tenant_id: UUID, post_id: UUID, content: bytes) -> SocialPost:
    """Refused once the publication is submitted: the validated photo cannot be swapped."""
    mime = _mime(content)
    async with tenant_session(tenant_id) as db:
        post = await db.scalar(select(SocialPost).where(SocialPost.id == post_id).with_for_update())
        if post is None:
            raise PostNotFound
        if post.platform != "facebook":
            raise UnsupportedPlatform
        if post.status not in EDITABLE_STATUSES:
            raise PostNotEditable
        asset = MediaAsset(
            tenant_id=tenant_id,
            storage_path=storage.save(tenant_id, content),
            mime=mime,
            size_bytes=len(content),
        )
        db.add(asset)
        await db.flush()
        post.media_id = asset.id
        events.record(db, tenant_id, "social_post.photo_added", "social_post", post_id)
        await db.flush()
        await db.refresh(post)
    return post


async def media_file(tenant_id: UUID, media_id: UUID) -> tuple[Path, str]:
    async with tenant_session(tenant_id) as db:
        asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise MediaNotFound
    return storage.path(asset.storage_path), asset.mime
