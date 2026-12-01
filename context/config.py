"""Environment configuration. No credentials are logged."""

import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    platform_url: str
    game_id: int
    target_groups: tuple[int, ...]
    username: str = ""
    password: str = ""
    token: str = ""
    api_path: str = "/api"
    host: str = "127.0.0.1"
    port: int = 8000
    napcat_token: str = ""
    poll_interval: float = 30
    cache_ttl: float = 15
    state_file: Path = Path("data/notices.sqlite3")
    replay_history: bool = False
    flag: str = ""
    leet_key: str = ""
    student_min_year: int = 21
    student_max_year: int = 26
    hammer_push_enabled: bool = False
    match_groups: tuple[int, ...] = ()
    operator_groups: tuple[int, ...] = ()

    @classmethod
    def from_env(cls):
        load_dotenv()

        def groups(name):
            raw = os.getenv(name, "").strip()
            if not raw:
                return ()
            items = json.loads(raw) if raw.startswith("[") else raw.split(",")
            return tuple(
                dict.fromkeys(int(str(i).strip()) for i in items if str(i).strip())
            )

        url = os.getenv("PLATFORM_URL", "").rstrip("/")
        if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc:
            raise ValueError("PLATFORM_URL must be an http(s) URL")
        game = int(os.getenv("PLATFORM_LISTENING_GAME_ID", "0"))
        match_groups = groups("MATCH_GROUP")
        operator_groups = groups("OPERATOR_GROUP")
        target_groups = groups("TARGET_GROUPS") or tuple(
            dict.fromkeys(match_groups + operator_groups)
        )
        if game <= 0 or not target_groups or any(g <= 0 for g in target_groups):
            raise ValueError(
                "Set positive PLATFORM_LISTENING_GAME_ID and TARGET_GROUPS "
                "(or MATCH_GROUP / OPERATOR_GROUP)"
            )
        username, password = (
            os.getenv("PLATFORM_USERNAME", ""),
            os.getenv("PLATFORM_PASSWORD", ""),
        )
        token = os.getenv("PLATFORM_TOKEN", "")
        if not token and not (username and password):
            raise ValueError(
                "Set PLATFORM_TOKEN or PLATFORM_USERNAME + PLATFORM_PASSWORD"
            )
        interval = float(os.getenv("POLL_INTERVAL", "30"))
        ttl = float(os.getenv("CACHE_TTL", "15"))
        port = int(os.getenv("PORT", "8000"))
        if (
            not math.isfinite(interval)
            or not math.isfinite(ttl)
            or interval < 5
            or ttl < 0
            or not 1 <= port <= 65535
        ):
            raise ValueError(
                "POLL_INTERVAL >= 5, CACHE_TTL >= 0, PORT in 1..65535 required"
            )
        student_min_year = int(os.getenv("STUDENT_MIN_YEAR", "21"))
        student_max_year = int(os.getenv("STUDENT_MAX_YEAR", "26"))
        if not 0 <= student_min_year <= student_max_year <= 99:
            raise ValueError("STUDENT_MIN_YEAR <= STUDENT_MAX_YEAR in 0..99 required")
        api_path = os.getenv("PLATFORM_API_PATH", "/api").strip("/")
        return cls(
            platform_url=url,
            game_id=game,
            target_groups=target_groups,
            username=username,
            password=password,
            token=token,
            api_path="/" + api_path if api_path else "",
            host=os.getenv("HOST", "127.0.0.1"),
            port=port,
            napcat_token=os.getenv("NAPCAT_TOKEN", ""),
            poll_interval=interval,
            cache_ttl=ttl,
            state_file=Path(os.getenv("STATE_FILE", "data/notices.sqlite3")),
            replay_history=os.getenv("REPLAY_HISTORY", "false").lower()
            in {"1", "true", "yes"},
            flag=os.getenv("FLAG", ""),
            leet_key=os.getenv("LEET_KEY", ""),
            student_min_year=student_min_year,
            student_max_year=student_max_year,
            hammer_push_enabled=os.getenv("HAMMER_PUSH_ENABLED", "0").lower()
            in {"1", "true", "yes"},
            match_groups=match_groups,
            operator_groups=operator_groups,
        )
