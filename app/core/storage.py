"""Files uploaded by the tenants, on the data volume shared by the API and the worker."""

from pathlib import Path
from uuid import UUID, uuid4

from app.config import get_settings


def save(tenant_id: UUID, content: bytes) -> str:
    relative = f"{tenant_id}/{uuid4().hex}"
    target = Path(get_settings().data_dir) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return relative


def read(relative: str) -> bytes:
    return (Path(get_settings().data_dir) / relative).read_bytes()
