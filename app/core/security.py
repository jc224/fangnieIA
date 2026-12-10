"""One-time codes, signatures, login rate limits and server-side sessions."""

import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from functools import lru_cache
from uuid import UUID, uuid4

from redis.asyncio import Redis

from app.config import get_settings
from app.core.errors import TooManyCodes

CODE_LIMIT = 5
IP_CODE_LIMIT = 20
CODE_LIMIT_WINDOW_SECONDS = 3600
SESSION_TTL_SECONDS = 12 * 3600
MIN_SECRET_KEY_LENGTH = 32
OAUTH_STATE_TTL_SECONDS = 600


@dataclass(frozen=True)
class Session:
    user_id: UUID
    tenant_id: UUID
    csrf_token: str


@lru_cache
def get_redis(url: str) -> Redis:
    client: Redis = Redis.from_url(url, decode_responses=True)
    return client


def _redis() -> Redis:
    return get_redis(get_settings().redis_url)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def generate_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def sign(value: str) -> str:
    key = get_settings().secret_key
    if len(key) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(f"SECRET_KEY must hold at least {MIN_SECRET_KEY_LENGTH} characters")
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()


def hash_code(code: str) -> str:
    return sign(code)


def matches(value: str, expected: str) -> bool:
    return hmac.compare_digest(value.encode(), expected.encode())


def valid_meta_signature(body: bytes, header: str, app_secret: str) -> bool:
    """X-Hub-Signature-256; refused while the app secret is not configured."""
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(app_secret) and matches(header, f"sha256={expected}")


async def create_oauth_state(context: str) -> str:
    state = secrets.token_urlsafe(32)
    await _redis().set(f"oauth_state:{_digest(state)}", context, ex=OAUTH_STATE_TTL_SECONDS)
    return state


async def consume_oauth_state(state: str) -> str | None:
    """Single use: a callback cannot be replayed."""
    context: str | None = await _redis().getdel(f"oauth_state:{_digest(state)}")
    return context


async def _enforce_limit(key: str, limit: int) -> None:
    """Sliding window over one hour; refused requests are not counted."""
    now = time.time()
    member = uuid4().hex
    async with _redis().pipeline(transaction=True) as pipeline:
        pipeline.zremrangebyscore(key, 0, now - CODE_LIMIT_WINDOW_SECONDS)
        pipeline.zadd(key, {member: now})
        pipeline.zcard(key)
        pipeline.expire(key, CODE_LIMIT_WINDOW_SECONDS)
        results = await pipeline.execute()
    if results[2] > limit:
        await _redis().zrem(key, member)
        raise TooManyCodes


async def enforce_code_rate_limit(phone: str) -> None:
    """Applied to unknown numbers too so they cannot be told apart."""
    await _enforce_limit(f"login_code_rate:{_digest(phone)}", CODE_LIMIT)


async def enforce_ip_rate_limit(address: str) -> None:
    await _enforce_limit(f"login_ip_rate:{_digest(address)}", IP_CODE_LIMIT)


def _session_key(token: str) -> str:
    return f"session:{_digest(token)}"


async def create_session(user_id: UUID, tenant_id: UUID) -> tuple[str, Session]:
    token = secrets.token_urlsafe(32)
    session = Session(user_id, tenant_id, secrets.token_urlsafe(32))
    payload = {
        "user_id": str(user_id),
        "tenant_id": str(tenant_id),
        "csrf_token": session.csrf_token,
    }
    await _redis().set(_session_key(token), json.dumps(payload), ex=SESSION_TTL_SECONDS)
    return token, session


async def read_session(token: str) -> Session | None:
    raw = await _redis().get(_session_key(token))
    if raw is None:
        return None
    data = json.loads(raw)
    return Session(UUID(data["user_id"]), UUID(data["tenant_id"]), data["csrf_token"])


async def delete_session(token: str) -> None:
    await _redis().delete(_session_key(token))
