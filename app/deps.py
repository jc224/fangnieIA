import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.core import security
from app.core.auth import Identity, load_identity
from app.core.errors import Forbidden, InvalidCsrfToken, NotAuthenticated

SESSION_COOKIE = "fangni_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class CurrentUser:
    identity: Identity
    csrf_token: str
    session_token: str


async def current_user(request: Request) -> CurrentUser:
    token = request.cookies.get(SESSION_COOKIE)
    session = await security.read_session(token) if token else None
    if token is None or session is None:
        raise NotAuthenticated
    # Reloaded on every request so that a removed member loses access at once.
    identity = await load_identity(session.user_id, session.tenant_id)
    if identity is None:
        raise NotAuthenticated
    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not hmac.compare_digest(sent.encode(), session.csrf_token.encode()):
            raise InvalidCsrfToken
    return CurrentUser(identity, session.csrf_token, token)


Authenticated = Annotated[CurrentUser, Depends(current_user)]


async def require_owner(user: Authenticated) -> CurrentUser:
    if user.identity.role != "owner":
        raise Forbidden
    return user


async def require_superadmin(user: Authenticated) -> CurrentUser:
    if not user.identity.is_superadmin:
        raise Forbidden
    return user
