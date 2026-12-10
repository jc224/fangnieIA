"""Files uploaded by the tenants, on the data volume shared by the API and the worker."""

from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID, uuid4

from app.config import get_settings
from app.core.errors import VideoTooLarge


def path(relative: str) -> Path:
    return Path(get_settings().data_dir) / relative


def _new_file(tenant_id: UUID) -> str:
    """The name is ours: the one given by the sender is never used."""
    relative = f"{tenant_id}/{uuid4().hex}"
    path(relative).parent.mkdir(parents=True, exist_ok=True)
    return relative


def save(tenant_id: UUID, content: bytes) -> str:
    relative = _new_file(tenant_id)
    path(relative).write_bytes(content)
    return relative


async def save_stream(tenant_id: UUID, chunks: AsyncIterator[bytes], max_bytes: int) -> str:
    """Written as it arrives; nothing is kept of a file over the limit or interrupted."""
    relative = _new_file(tenant_id)
    size, complete = 0, False
    try:
        with path(relative).open("wb") as target:
            async for chunk in chunks:
                size += len(chunk)
                if size > max_bytes:
                    raise VideoTooLarge
                target.write(chunk)
        complete = True
    finally:
        if not complete:
            delete(relative)
    return relative


def delete(relative: str) -> None:
    path(relative).unlink(missing_ok=True)


def read(relative: str) -> bytes:
    return path(relative).read_bytes()
