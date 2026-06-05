from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.session import get_session

_bearer = HTTPBearer(auto_error=False)


async def get_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    if credentials:
        return credentials.credentials

    token = get_session(request).get("github_token")
    if token:
        return token

    raise HTTPException(status_code=401, detail="Not authenticated")
