import httpx
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, JSONResponse
from app.config import settings
from app.session import get_session, set_session, clear_session

router = APIRouter(prefix="/auth", tags=["auth"])

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"


@router.get("/login")
def login():
    params = f"client_id={settings.github_client_id}&scope=repo,read:user"
    return RedirectResponse(f"{GITHUB_AUTHORIZE_URL}?{params}")


@router.get("/callback")
async def callback(code: str, request: Request):
    async with httpx.AsyncClient() as client:
        r = await client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.github_client_id,
                "client_secret": settings.github_client_secret,
                "code": code,
            },
        )
        data = r.json()

    token = data.get("access_token")
    if not token:
        return JSONResponse({"error": "OAuth failed", "detail": data}, status_code=400)

    response = RedirectResponse("/dashboard/me", status_code=302)
    set_session(response, {"github_token": token})
    return response


@router.get("/logout")
def logout():
    response = RedirectResponse("/")
    clear_session(response)
    return response


@router.get("/token", summary="Get your GitHub token (for use in Swagger Authorize)")
async def get_token_endpoint(request: Request):
    from app.session import get_session
    token = get_session(request).get("github_token")
    if not token:
        return JSONResponse({"error": "not authenticated — visit /auth/login first"}, status_code=401)
    return {"token": token, "hint": "Click 'Authorize' in /docs and paste: Bearer <token>"}


@router.get("/me")
async def me(request: Request):
    session = get_session(request)
    token = session.get("github_token")
    if not token:
        return JSONResponse({"error": "not authenticated"}, status_code=401)
    from app.services.github import GitHubClient
    user = await GitHubClient(token).get_user()
    return {"login": user["login"], "avatar_url": user["avatar_url"], "name": user.get("name")}
