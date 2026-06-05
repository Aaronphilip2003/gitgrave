import httpx
from typing import Any

GITHUB_API = "https://api.github.com"


class GitHubClient:
    def __init__(self, token: str):
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def get(self, path: str, params: dict = None) -> Any:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(f"{GITHUB_API}{path}", headers=self.headers, params=params)
            r.raise_for_status()
            return r.json()

    async def get_paginated(self, path: str, params: dict = None, max_pages: int = 10) -> list:
        results = []
        page = 1
        base_params = params or {}
        async with httpx.AsyncClient(timeout=30) as client:
            while page <= max_pages:
                r = await client.get(
                    f"{GITHUB_API}{path}",
                    headers=self.headers,
                    params={**base_params, "per_page": 100, "page": page},
                )
                r.raise_for_status()
                batch = r.json()
                if not batch:
                    break
                results.extend(batch)
                if len(batch) < 100:
                    break
                page += 1
        return results

    async def get_user(self) -> dict:
        return await self.get("/user")

    async def get_repos(self) -> list[dict]:
        return await self.get_paginated("/user/repos", {"sort": "updated", "affiliation": "owner"})

    async def get_commits(self, owner: str, repo: str, max_pages: int = 10) -> list:
        return await self.get_paginated(f"/repos/{owner}/{repo}/commits", max_pages=max_pages)

    async def get_contributors(self, owner: str, repo: str) -> list:
        try:
            return await self.get_paginated(f"/repos/{owner}/{repo}/contributors")
        except Exception:
            return []

    async def get_languages(self, owner: str, repo: str) -> dict:
        return await self.get(f"/repos/{owner}/{repo}/languages")

    async def get_branches(self, owner: str, repo: str) -> list:
        return await self.get_paginated(f"/repos/{owner}/{repo}/branches")

    async def get_tags(self, owner: str, repo: str) -> list:
        try:
            return await self.get_paginated(f"/repos/{owner}/{repo}/tags")
        except Exception:
            return []

    async def get_releases(self, owner: str, repo: str) -> list:
        try:
            return await self.get_paginated(f"/repos/{owner}/{repo}/releases")
        except Exception:
            return []

    async def get_readme(self, owner: str, repo: str) -> dict | None:
        try:
            return await self.get(f"/repos/{owner}/{repo}/readme")
        except Exception:
            return None

    async def get_commit_activity(self, owner: str, repo: str) -> list:
        """Weekly commit counts for the last 52 weeks."""
        try:
            return await self.get(f"/repos/{owner}/{repo}/stats/commit_activity")
        except Exception:
            return []

    async def get_contributor_stats(self, owner: str, repo: str) -> list:
        """Total commits per contributor with weekly breakdown."""
        try:
            return await self.get(f"/repos/{owner}/{repo}/stats/contributors")
        except Exception:
            return []

    async def get_punch_card(self, owner: str, repo: str) -> list:
        """Commits by day-of-week and hour [day, hour, count]."""
        try:
            return await self.get(f"/repos/{owner}/{repo}/stats/punch_card")
        except Exception:
            return []

    async def get_code_frequency(self, owner: str, repo: str) -> list:
        """Weekly additions and deletions [timestamp, additions, deletions]."""
        try:
            return await self.get(f"/repos/{owner}/{repo}/stats/code_frequency")
        except Exception:
            return []
