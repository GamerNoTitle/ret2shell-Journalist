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

    @classmethod
    def from_env(cls):
        load_dotenv()
        url = os.getenv("PLATFORM_URL", "").rstrip("/")
        if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc:
            raise ValueError("PLATFORM_URL must be an http(s) URL")
        game = int(os.getenv("PLATFORM_LISTENING_GAME_ID", "0"))
        raw = os.getenv("TARGET_GROUPS", "")
        groups = json.loads(raw) if raw.strip().startswith("[") else raw.split(",")
        groups = tuple(
            dict.fromkeys(int(str(g).strip()) for g in groups if str(g).strip())
        )
        if game <= 0 or not groups or any(g <= 0 for g in groups):
            raise ValueError(
                "Set positive PLATFORM_LISTENING_GAME_ID and TARGET_GROUPS"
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
        api_path = os.getenv("PLATFORM_API_PATH", "/api").strip("/")
        return cls(
            url,
            game,
            groups,
            username,
            password,
            token,
            "/" + api_path if api_path else "",
            os.getenv("HOST", "127.0.0.1"),
            port,
            os.getenv("NAPCAT_TOKEN", ""),
            interval,
            ttl,
            Path(os.getenv("STATE_FILE", "data/notices.sqlite3")),
            os.getenv("REPLAY_HISTORY", "false").lower() in {"1", "true", "yes"},
        )
