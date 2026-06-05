import asyncio
from collections import Counter, defaultdict
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from app.dependencies import get_token
from app.services.github import GitHubClient
from app.services.classifier import enrich, _days_since

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


# ── helpers ──────────────────────────────────────────────────────────────────

async def _fetch_all(client: GitHubClient):
    user, repos = await asyncio.gather(client.get_user(), client.get_repos())
    return user, repos


def _parse_dt(iso: str | None) -> datetime | None:
    if not iso:
        return None
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


# ── existing endpoints ────────────────────────────────────────────────────────

@router.get("/me")
async def overview(token: str = Depends(get_token)):
    client = GitHubClient(token)
    user, raw_repos = await _fetch_all(client)

    repos = [enrich(r) for r in raw_repos if not r["fork"]]
    status_counts = Counter(r["status"] for r in repos)
    languages = Counter(r["language"] for r in repos if r["language"])
    lifespans = [r["lifespan_days"] for r in repos if r["lifespan_days"] is not None]
    survived_6m = sum(1 for r in repos if (r["lifespan_days"] or 0) >= 180)
    longest = max(repos, key=lambda r: r["lifespan_days"] or 0, default=None)

    return {
        "user": {
            "login": user["login"],
            "name": user.get("name"),
            "avatar_url": user["avatar_url"],
        },
        "stats": {
            "total": len(repos),
            "alive": status_counts["alive"],
            "sleeping": status_counts["sleeping"],
            "dead": status_counts["dead"],
            "resurrected": status_counts.get("resurrected", 0),
            "survived_6_months": survived_6m,
            "longest_project": longest["name"] if longest else None,
            "longest_project_days": longest["lifespan_days"] if longest else None,
            "average_lifespan_days": round(sum(lifespans) / len(lifespans)) if lifespans else None,
        },
        "top_languages": languages.most_common(10),
        "repos": repos,
    }


@router.get("/cemetery")
async def cemetery(token: str = Depends(get_token)):
    client = GitHubClient(token)
    _, raw_repos = await _fetch_all(client)

    dead = [enrich(r) for r in raw_repos if not r["fork"] and enrich(r)["status"] == "dead"]
    dead.sort(key=lambda r: r["days_since_activity"] or 0, reverse=True)
    return {"count": len(dead), "repos": dead}


# ── endpoint 2: timeline ──────────────────────────────────────────────────────

@router.get("/timeline")
async def timeline(token: str = Depends(get_token)):
    """All repos grouped by year of creation."""
    client = GitHubClient(token)
    _, raw_repos = await _fetch_all(client)

    by_year: dict[int, list] = defaultdict(list)
    for r in raw_repos:
        if r["fork"]:
            continue
        dt = _parse_dt(r.get("created_at"))
        year = dt.year if dt else 0
        by_year[year].append({
            "name": r["name"],
            "status": enrich(r)["status"],
            "language": r.get("language"),
            "created_at": r.get("created_at"),
            "pushed_at": r.get("pushed_at"),
            "description": r.get("description"),
            "url": r["html_url"],
            "stars": r.get("stargazers_count", 0),
        })

    timeline_data = []
    for year in sorted(by_year.keys(), reverse=True):
        repos_in_year = by_year[year]
        status_counts = Counter(r["status"] for r in repos_in_year)
        timeline_data.append({
            "year": year,
            "total": len(repos_in_year),
            "alive": status_counts.get("alive", 0),
            "sleeping": status_counts.get("sleeping", 0),
            "dead": status_counts.get("dead", 0),
            "repos": sorted(repos_in_year, key=lambda r: r["created_at"] or "", reverse=True),
        })

    return {"years": timeline_data}


# ── endpoint 5: wrapped ───────────────────────────────────────────────────────

@router.get("/wrapped")
async def wrapped(token: str = Depends(get_token)):
    """Single endpoint — everything about your dev history."""
    client = GitHubClient(token)
    user, raw_repos = await _fetch_all(client)

    own_repos = [r for r in raw_repos if not r["fork"]]
    repos = [enrich(r) for r in own_repos]

    status_counts = Counter(r["status"] for r in repos)
    languages = Counter(r["language"] for r in repos if r["language"])
    lifespans = [r["lifespan_days"] for r in repos if r["lifespan_days"] is not None]

    # year breakdown
    by_year: dict[int, list] = defaultdict(list)
    for r in repos:
        dt = _parse_dt(r["created_at"])
        year = dt.year if dt else 0
        by_year[year].append(r)

    yearly_summary = [
        {
            "year": year,
            "started": len(rs),
            "dead": sum(1 for r in rs if r["status"] == "dead"),
            "alive": sum(1 for r in rs if r["status"] == "alive"),
            "top_language": Counter(r["language"] for r in rs if r["language"]).most_common(1)[0][0]
                            if any(r["language"] for r in rs) else None,
        }
        for year, rs in sorted(by_year.items(), reverse=True)
    ]

    # language survival
    lang_lifespans: dict[str, list] = defaultdict(list)
    for r in repos:
        if r["language"] and r["lifespan_days"] is not None:
            lang_lifespans[r["language"]].append(r["lifespan_days"])

    language_survival = sorted(
        [
            {"language": lang, "avg_lifespan_days": round(sum(ls) / len(ls)), "project_count": len(ls)}
            for lang, ls in lang_lifespans.items()
        ],
        key=lambda x: x["avg_lifespan_days"],
        reverse=True,
    )

    longest = max(repos, key=lambda r: r["lifespan_days"] or 0, default=None)
    most_starred = max(repos, key=lambda r: r["stargazers_count"], default=None)

    return {
        "user": {
            "login": user["login"],
            "name": user.get("name"),
            "avatar_url": user["avatar_url"],
            "public_repos": user.get("public_repos"),
            "followers": user.get("followers"),
            "following": user.get("following"),
            "account_created_at": user.get("created_at"),
        },
        "overview": {
            "total_repos": len(repos),
            "alive": status_counts.get("alive", 0),
            "sleeping": status_counts.get("sleeping", 0),
            "dead": status_counts.get("dead", 0),
            "resurrected": status_counts.get("resurrected", 0),
            "survived_6_months": sum(1 for r in repos if (r["lifespan_days"] or 0) >= 180),
            "average_lifespan_days": round(sum(lifespans) / len(lifespans)) if lifespans else None,
            "total_stars": sum(r["stargazers_count"] for r in repos),
            "total_forks": sum(r["forks_count"] for r in repos),
        },
        "highlights": {
            "longest_project": {"name": longest["name"], "days": longest["lifespan_days"]} if longest else None,
            "most_starred": {"name": most_starred["name"], "stars": most_starred["stargazers_count"]} if most_starred else None,
            "favourite_language": languages.most_common(1)[0][0] if languages else None,
            "languages_used": len(languages),
        },
        "top_languages": languages.most_common(10),
        "language_survival": language_survival,
        "yearly_breakdown": yearly_summary,
        "all_repos": repos,
    }


# ── endpoint 6: commit history ────────────────────────────────────────────────

@router.get("/repo/{owner}/{repo_name}/commits")
async def repo_commits(owner: str, repo_name: str, token: str = Depends(get_token)):
    """Full commit history for a repo with parsed metadata."""
    client = GitHubClient(token)
    raw_commits = await client.get_commits(owner, repo_name)

    commits = []
    for c in raw_commits:
        commit_data = c.get("commit", {})
        author = commit_data.get("author", {})
        committer = commit_data.get("committer", {})
        gh_author = c.get("author") or {}
        commits.append({
            "sha": c["sha"],
            "short_sha": c["sha"][:7],
            "message": commit_data.get("message", ""),
            "author": {
                "name": author.get("name"),
                "email": author.get("email"),
                "date": author.get("date"),
                "github_login": gh_author.get("login"),
                "avatar_url": gh_author.get("avatar_url"),
            },
            "committer": {
                "name": committer.get("name"),
                "date": committer.get("date"),
            },
            "url": c.get("html_url"),
            "comment_count": commit_data.get("comment_count", 0),
        })

    if not commits:
        return {"total": 0, "commits": []}

    first_commit = commits[-1]
    last_commit = commits[0]

    first_dt = _parse_dt(first_commit["author"]["date"])
    last_dt = _parse_dt(last_commit["author"]["date"])
    lifespan = (last_dt - first_dt).days if first_dt and last_dt else None

    # commits per month
    by_month: dict[str, int] = defaultdict(int)
    by_day_of_week: dict[str, int] = defaultdict(int)
    by_hour: dict[int, int] = defaultdict(int)
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    for c in commits:
        dt = _parse_dt(c["author"]["date"])
        if dt:
            by_month[dt.strftime("%Y-%m")] += 1
            by_day_of_week[days[dt.weekday()] ] += 1
            by_hour[dt.hour] += 1

    most_active_month = max(by_month.items(), key=lambda x: x[1]) if by_month else None
    most_active_day = max(by_day_of_week.items(), key=lambda x: x[1]) if by_day_of_week else None
    most_active_hour = max(by_hour.items(), key=lambda x: x[1]) if by_hour else None

    return {
        "total": len(commits),
        "first_commit": first_commit,
        "last_commit": last_commit,
        "lifespan_days": lifespan,
        "activity": {
            "most_active_month": most_active_month,
            "most_active_day": most_active_day,
            "most_active_hour": f"{most_active_hour[0]:02d}:00" if most_active_hour else None,
            "by_month": dict(sorted(by_month.items())),
            "by_day_of_week": dict(by_day_of_week),
            "by_hour": {f"{h:02d}:00": count for h, count in sorted(by_hour.items())},
        },
        "commits": commits,
    }


# ── endpoint 7: full repo deep dive ──────────────────────────────────────────

@router.get("/repo/{owner}/{repo_name}/full")
async def repo_full(owner: str, repo_name: str, token: str = Depends(get_token)):
    """Everything about a repo — metadata, commits, languages, contributors, branches, tags, releases, activity stats."""
    client = GitHubClient(token)

    # fire everything in parallel
    (
        raw,
        languages,
        commits_raw,
        contributors,
        branches,
        tags,
        releases,
        readme,
        commit_activity,
        contributor_stats,
        punch_card,
        code_frequency,
    ) = await asyncio.gather(
        client.get(f"/repos/{owner}/{repo_name}"),
        client.get_languages(owner, repo_name),
        client.get_commits(owner, repo_name, max_pages=20),
        client.get_contributors(owner, repo_name),
        client.get_branches(owner, repo_name),
        client.get_tags(owner, repo_name),
        client.get_releases(owner, repo_name),
        client.get_readme(owner, repo_name),
        client.get_commit_activity(owner, repo_name),
        client.get_contributor_stats(owner, repo_name),
        client.get_punch_card(owner, repo_name),
        client.get_code_frequency(owner, repo_name),
    )

    base = enrich(raw)

    # language percentages
    total_bytes = sum(languages.values()) or 1
    language_breakdown = [
        {
            "language": lang,
            "bytes": bytes_,
            "percentage": round(bytes_ / total_bytes * 100, 2),
        }
        for lang, bytes_ in sorted(languages.items(), key=lambda x: x[1], reverse=True)
    ]

    # commits
    parsed_commits = []
    by_month: dict[str, int] = defaultdict(int)
    by_day: dict[str, int] = defaultdict(int)
    by_hour: dict[int, int] = defaultdict(int)
    authors: dict[str, int] = defaultdict(int)
    days_of_week = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    for c in commits_raw:
        commit_data = c.get("commit", {})
        author_data = commit_data.get("author", {})
        gh_author = c.get("author") or {}
        dt = _parse_dt(author_data.get("date"))
        login = gh_author.get("login") or author_data.get("name", "unknown")
        authors[login] += 1
        if dt:
            by_month[dt.strftime("%Y-%m")] += 1
            by_day[days_of_week[dt.weekday()]] += 1
            by_hour[dt.hour] += 1
        parsed_commits.append({
            "sha": c["sha"],
            "short_sha": c["sha"][:7],
            "message": commit_data.get("message", ""),
            "author_name": author_data.get("name"),
            "author_email": author_data.get("email"),
            "author_login": gh_author.get("login"),
            "date": author_data.get("date"),
            "url": c.get("html_url"),
        })

    first_dt = _parse_dt(parsed_commits[-1]["date"]) if parsed_commits else None
    last_dt = _parse_dt(parsed_commits[0]["date"]) if parsed_commits else None
    commit_lifespan = (last_dt - first_dt).days if first_dt and last_dt else None

    # contributors summary
    contributors_summary = [
        {
            "login": c.get("login"),
            "avatar_url": c.get("avatar_url"),
            "contributions": c.get("contributions", 0),
            "profile_url": c.get("html_url"),
        }
        for c in contributors
    ]

    # releases summary
    releases_summary = [
        {
            "tag": r.get("tag_name"),
            "name": r.get("name"),
            "published_at": r.get("published_at"),
            "prerelease": r.get("prerelease"),
            "body": r.get("body"),
            "url": r.get("html_url"),
        }
        for r in releases
    ]

    # punch card: busiest day/hour
    busiest_slot = None
    if punch_card:
        slot = max(punch_card, key=lambda x: x[2])
        busiest_slot = {
            "day": days_of_week[slot[0]] if slot[0] < 7 else slot[0],
            "hour": f"{slot[1]:02d}:00",
            "commits": slot[2],
        }

    # code frequency totals
    total_additions = sum(w[1] for w in code_frequency if len(w) > 1)
    total_deletions = sum(abs(w[2]) for w in code_frequency if len(w) > 2)

    return {
        "meta": {
            **base,
            "default_branch": raw.get("default_branch"),
            "homepage": raw.get("homepage"),
            "license": raw.get("license", {}).get("name") if raw.get("license") else None,
            "archived": raw.get("archived"),
            "disabled": raw.get("disabled"),
            "visibility": raw.get("visibility"),
            "allow_forking": raw.get("allow_forking"),
            "watchers_count": raw.get("watchers_count", 0),
            "network_count": raw.get("network_count", 0),
            "subscribers_count": raw.get("subscribers_count", 0),
        },
        "languages": language_breakdown,
        "code_stats": {
            "total_bytes": total_bytes,
            "total_additions": total_additions,
            "total_deletions": total_deletions,
            "net_lines": total_additions - total_deletions,
        },
        "commits": {
            "total": len(parsed_commits),
            "first_commit_date": parsed_commits[-1]["date"] if parsed_commits else None,
            "last_commit_date": parsed_commits[0]["date"] if parsed_commits else None,
            "commit_lifespan_days": commit_lifespan,
            "most_active_month": max(by_month.items(), key=lambda x: x[1]) if by_month else None,
            "most_active_day": max(by_day.items(), key=lambda x: x[1]) if by_day else None,
            "most_active_hour": f"{max(by_hour.items(), key=lambda x: x[1])[0]:02d}:00" if by_hour else None,
            "busiest_slot": busiest_slot,
            "by_month": dict(sorted(by_month.items())),
            "by_day_of_week": dict(by_day),
            "by_hour": {f"{h:02d}:00": count for h, count in sorted(by_hour.items())},
            "top_committers": sorted(
                [{"login": l, "commits": c} for l, c in authors.items()],
                key=lambda x: x["commits"], reverse=True
            ),
            "history": parsed_commits,
        },
        "contributors": {
            "total": len(contributors_summary),
            "list": contributors_summary,
        },
        "branches": {
            "total": len(branches),
            "names": [b["name"] for b in branches],
        },
        "tags": {
            "total": len(tags),
            "names": [t["name"] for t in tags],
        },
        "releases": {
            "total": len(releases_summary),
            "list": releases_summary,
        },
        "readme": {
            "exists": readme is not None,
            "name": readme.get("name") if readme else None,
            "size_bytes": readme.get("size") if readme else None,
            "url": readme.get("html_url") if readme else None,
            "download_url": readme.get("download_url") if readme else None,
        },
        "weekly_commit_activity": commit_activity,
        "contributor_stats": contributor_stats,
    }


# ── existing single repo endpoint ────────────────────────────────────────────

@router.get("/repo/{owner}/{repo_name}")
async def repo_detail(owner: str, repo_name: str, token: str = Depends(get_token)):
    client = GitHubClient(token)
    raw = await client.get(f"/repos/{owner}/{repo_name}")
    languages = await client.get_languages(owner, repo_name)
    return {**enrich(raw), "languages_bytes": languages}
