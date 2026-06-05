from itsdangerous import URLSafeSerializer
from fastapi import Request, Response
from app.config import settings

_serializer = URLSafeSerializer(settings.secret_key, salt="session")

COOKIE_NAME = "gitgrave_session"


def get_session(request: Request) -> dict:
    cookie = request.cookies.get(COOKIE_NAME)
    if not cookie:
        return {}
    try:
        return _serializer.loads(cookie)
    except Exception:
        return {}


def set_session(response: Response, data: dict) -> None:
    response.set_cookie(
        COOKIE_NAME,
        _serializer.dumps(data),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 7,  # 7 days
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME)
