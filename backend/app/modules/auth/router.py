"""Auth endpoints: register, login, refresh, logout."""

from fastapi import APIRouter, Request, Response, status

from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import enforce_rate_limit
from app.core.request_context import resolve_client_ip as client_ip
from app.core.security import create_access_token
from app.modules.auth import service
from app.modules.auth.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from app.modules.auth.dependencies import DbSession
from app.modules.auth.schemas import (
    LoginRequest,
    LoginResponse,
    OrgSummary,
    RegisterRequest,
    RegisterResponse,
)
from app.modules.users.schemas import user_out

router = APIRouter(prefix="/auth", tags=["auth"])


def _ip(request: Request) -> str:
    return client_ip(request) or "unknown"


def _client_info(request: Request) -> dict:
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip_address": client_ip(request),
    }


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, request: Request, db: DbSession) -> RegisterResponse:
    # Max 5 sign-ups per hour per IP address: stops mass fake accounts.
    enforce_rate_limit(f"rl:register:{_ip(request)}", limit=5, window_seconds=3600)
    user, org = service.register_user(db, data)
    return RegisterResponse(user=user_out(user), organization=OrgSummary.model_validate(org))


@router.post("/login", response_model=LoginResponse)
def login(data: LoginRequest, request: Request, response: Response, db: DbSession):
    # Password guessing protection:
    # - max 5 attempts per minute for one email from one IP (guessing one account)
    # - max 20 attempts per minute from one IP (trying many accounts, "password spraying")
    ip = _ip(request)
    enforce_rate_limit(f"rl:login:{ip}", limit=20, window_seconds=60)
    enforce_rate_limit(f"rl:login:{ip}:{data.email.lower()}", limit=5, window_seconds=60)
    user = service.authenticate(db, data.email, data.password)
    refresh = service.issue_refresh_token(db, user.id, **_client_info(request))
    set_auth_cookies(response, create_access_token(user.id), refresh)
    return LoginResponse(user=user_out(user))


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
def refresh(request: Request, response: Response, db: DbSession) -> None:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise UnauthorizedError("No session. Please log in.")
    user_id, new_refresh = service.rotate_refresh_token(db, raw, **_client_info(request))
    set_auth_cookies(response, create_access_token(user_id), new_refresh)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DbSession) -> None:
    service.logout(db, request.cookies.get(REFRESH_COOKIE))
    clear_auth_cookies(response)
