"""Read-only ret2shell REST adapter (the API returns bare objects/tuples)."""

import asyncio
import time
from collections import Counter
from datetime import datetime

import httpx
from pydantic import BaseModel, Field, ValidationError


class PlatformError(Exception):
    def __init__(self, message, status=None, retry_after=0):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class History(BaseModel):
    score: float
    changed_at: int
    challenge_id: int | None = None
    blood_state: int | None = None


class Team(BaseModel):
    id: int
    name: str
    score: float
    history: list[History] = Field(default_factory=list)


class Tag(BaseModel):
    name: str
    primary: bool = False


class Challenge(BaseModel):
    id: int
    name: str
    score: float
    updated_at: int = 0
    tag: list[Tag] = Field(default_factory=list)

    @property
    def category(self):
        return (
            "/".join(t.name for t in self.tag if t.primary)
            or "/".join(t.name for t in self.tag)
            or "未分类"
        )


class Notification(BaseModel):
    id: int
    title: str
    content: str
    published_at: int


class PlatformClient:
    def __init__(self, settings, store, transport=None):
        self.settings = settings
        self.store = store
        self.token = store.get_token() or settings.token
        self.http = httpx.AsyncClient(
            base_url=settings.platform_url + settings.api_path + "/",
            timeout=15,
            transport=transport,
            follow_redirects=False,
        )
        self.lock = asyncio.Lock()
        self.cache = {}
        self.updated = {}
        self.cache_lock = asyncio.Lock()

    async def close(self):
        await self.http.aclose()

    async def get(self, path, params=None):
        # Serialize requests: Set-Token rotation invalidates the previous bearer.
        async with self.lock:
            headers = {"Authorization": "Bearer " + self.token} if self.token else {}
            auth = (
                None
                if self.token
                else httpx.BasicAuth(self.settings.username, self.settings.password)
            )
            try:
                response = await self.http.get(
                    path, params=params, headers=headers, auth=auth
                )
            except httpx.HTTPError as exc:
                raise PlatformError("平台网络请求失败") from exc
            replacement = response.headers.get("set-token")
            if replacement:
                self.store.set_token(replacement)
                self.token = replacement
            if response.status_code >= 300:
                retry = response.headers.get("retry-after", "0")
                try:
                    delay = max(0, float(retry))
                except ValueError:
                    delay = 0
                raise PlatformError(
                    f"平台返回 HTTP {response.status_code}", response.status_code, delay
                )
            try:
                return response.json()
            except ValueError as exc:
                raise PlatformError("平台返回了非 JSON 数据，请检查 API 前缀") from exc

    async def cached(self, key, loader, force=False):
        async with self.cache_lock:
            now = time.monotonic()
            if (
                not force
                and key in self.cache
                and now - self.cache[key][0] < self.settings.cache_ttl
            ):
                return self.cache[key][1]
            try:
                value = await loader()
            except (
                ValidationError,
                TypeError,
                KeyError,
                IndexError,
                ValueError,
            ) as exc:
                raise PlatformError("平台响应结构不符合当前 ret2shell API") from exc
            self.cache[key] = (time.monotonic(), value)
            self.updated[key] = datetime.now().astimezone()
            return value

    async def fetch_scoreboard(self, force=False):
        async def load():
            teams = {}
            page = 1
            while True:
                rows, total = await self.get(
                    f"game/{self.settings.game_id}/team",
                    {
                        "min_state": 3,
                        "order": "score",
                        "asc": "false",
                        "page": page,
                        "page_size": 100,
                    },
                )
                for row in rows:
                    team = Team.model_validate(row)
                    teams[team.id] = team
                if page * 100 >= total:
                    break
                if not rows or page >= 10000:
                    raise PlatformError("排行榜分页异常")
                page += 1
            # Preserve server ordering (score DESC, last_active_at ASC).
            return list(teams.values())

        return await self.cached("scoreboard", load, force)

    async def fetch_challenges(self, force=False):
        async def load():
            rows, _ = await self.get(f"game/{self.settings.game_id}/challenge")
            return [Challenge.model_validate(row) for row in rows]

        return await self.cached("challenges", load, force)

    async def fetch_notice(self):
        data = await self.get(f"game/{self.settings.game_id}/notification")
        try:
            return sorted(
                (Notification.model_validate(n) for n in data),
                key=lambda n: (n.published_at, n.id),
            )
        except (ValidationError, TypeError) as exc:
            raise PlatformError("公告响应结构错误") from exc

    async def fetch_team_solves(self, team_id):
        data = await self.get(f"game/{self.settings.game_id}/team/{team_id}/solve")
        if not isinstance(data, list):
            raise PlatformError("队伍解题响应结构错误")
        return data


def solve_counts(teams):
    counts = Counter()
    for team in teams:
        counts.update(
            {h.challenge_id for h in team.history if h.challenge_id is not None}
        )
    return counts
