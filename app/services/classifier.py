from datetime import datetime, timezone
from typing import Literal

Status = Literal["alive", "sleeping", "dead", "resurrected"]

_ALIVE_DAYS = 30
_SLEEPING_DAYS = 90


def _days_since(iso_date: str | None) -> float | None:
    if not iso_date:
        return None
    last = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - last).days


def classify(repo: dict) -> Status:
    pushed_at = repo.get("pushed_at")
    days = _days_since(pushed_at)

    if days is None:
        return "dead"

    if days <= _ALIVE_DAYS:
        return "alive"
    if days <= _SLEEPING_DAYS:
        return "sleeping"
    return "dead"


def enrich(repo: dict) -> dict:
    """Return a cleaned, enriched version of a raw GitHub repo object."""
    created_at = repo.get("created_at")
    pushed_at = repo.get("pushed_at")
    days_since_push = _days_since(pushed_at)
    created_days = _days_since(created_at)

    status = classify(repo)

    lifespan_days = None
    if created_days is not None and days_since_push is not None:
        lifespan_days = max(0, created_days - days_since_push)

    return {
        "id": repo["id"],
        "name": repo["name"],
        "full_name": repo["full_name"],
        "description": repo.get("description"),
        "url": repo["html_url"],
        "private": repo["private"],
        "fork": repo["fork"],
        "language": repo.get("language"),
        "stargazers_count": repo.get("stargazers_count", 0),
        "forks_count": repo.get("forks_count", 0),
        "open_issues_count": repo.get("open_issues_count", 0),
        "created_at": created_at,
        "pushed_at": pushed_at,
        "days_since_activity": days_since_push,
        "lifespan_days": lifespan_days,
        "status": status,
        "topics": repo.get("topics", []),
        "size": repo.get("size", 0),
    }
