from fastapi import FastAPI, Depends
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer
from app.routers import auth, dashboard

security = HTTPBearer(auto_error=False)

app = FastAPI(
    title="GitGrave",
    description="Every developer has a graveyard. See yours.",
    swagger_ui_parameters={"withCredentials": True},
)

app.include_router(auth.router)
app.include_router(dashboard.router)


@app.get("/")
def root():
    return JSONResponse({
        "app": "GitGrave",
        "tagline": "Every developer has a graveyard. See yours.",
        "login": "/auth/login",
    })
