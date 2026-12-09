from dataclasses import asdict

from fastapi import APIRouter, BackgroundTasks, Request, Response, status

from app.config import get_settings
from app.connectors.whatsapp import get_whatsapp
from app.core import auth, security
from app.deps import SESSION_COOKIE, Authenticated
from app.schemas.auth import CodeRequest, CodeVerification, Me

router = APIRouter()


def _me(identity: auth.Identity, csrf_token: str) -> Me:
    return Me(**asdict(identity), csrf_token=csrf_token)


@router.post("/auth/request-code", status_code=status.HTTP_202_ACCEPTED)
async def request_code(body: CodeRequest, request: Request, tasks: BackgroundTasks) -> None:
    whatsapp = get_whatsapp()
    # Never read X-Forwarded-For here: uvicorn sets the client from trusted proxies only.
    await security.enforce_ip_rate_limit(request.client.host if request.client else "unknown")
    code = await auth.issue_code(body.phone)
    # Same answer for unknown numbers; sending after the response keeps the timing close.
    if code:
        tasks.add_task(whatsapp.send_login_code, body.phone, code)


@router.post("/auth/verify")
async def verify(body: CodeVerification, response: Response) -> Me:
    identity = await auth.verify_code(body.phone, body.code)
    token, session = await security.create_session(identity.user_id, identity.tenant_id)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=security.SESSION_TTL_SECONDS,
        httponly=True,
        secure=get_settings().app_env != "dev",
        samesite="lax",
    )
    return _me(identity, session.csrf_token)


@router.get("/me")
async def me(user: Authenticated) -> Me:
    return _me(user.identity, user.csrf_token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(user: Authenticated, response: Response) -> None:
    await security.delete_session(user.session_token)
    response.delete_cookie(SESSION_COOKIE)
    auth.access_log.info("logout for user %s", user.identity.user_id)
