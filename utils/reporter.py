import asyncio
import hashlib
import logging
import random
from datetime import datetime

from napcat import NapcatError
from ret2shell import PlatformError


def timestamp(seconds):
    return datetime.fromtimestamp(seconds).astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def blood_events(teams, challenges):
    by_id = {c.id: c for c in challenges}
    result = []
    for team in teams:
        for h in team.history:
            if h.challenge_id is None or h.blood_state not in {1, 2, 3}:
                continue
            c = by_id.get(h.challenge_id)
            name = c.name if c else f"#{h.challenge_id}"
            category = f"[{c.category}] " if c else ""
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}[h.blood_state]
            text = f"{medal} 队伍 {team.name} 斩获了 {category}{name} 的第{h.blood_state}滴血！\n时间：{timestamp(h.changed_at)}"
            result.append(
                (
                    h.changed_at,
                    f"blood:{team.id}:{h.challenge_id}:{h.blood_state}",
                    text,
                )
            )
    return [(key, text) for _, key, text in sorted(result)]


def hammer_events(sessions, challenges=None):
    """One event per session state; the key changes only when a new message arrives."""
    by_id = {c.id: c for c in challenges or ()}
    result = []
    for session in sessions:
        message = (session.get("last_message") or "").strip()
        if not message:
            continue
        digest = hashlib.sha1(message.encode("utf-8")).hexdigest()[:8]
        key = (
            f"hammer:{session.get('team_id')}:{session.get('challenge_id')}:"
            f"{session.get('last_active_at')}:{digest}"
        )
        challenge = by_id.get(session.get("challenge_id"))
        title = challenge.label if challenge else session.get("challenge_name")
        text = (
            f"🔨 锤子反馈 · 队伍 {session.get('team_name')} / 题目 {title}\n"
            f"时间：{timestamp(session.get('last_active_at'))}\n"
            f"{message}"
        )
        result.append((session.get("last_active_at") or 0, key, text))
    return [(key, text) for _, key, text in sorted(result)]


FORWARD_THRESHOLD = 3000
FORWARD_CHUNK = 2000


def split_message(text, limit=FORWARD_CHUNK):
    """Split in order, flushing the pending chunk before slicing an oversized line."""
    chunks, current = [], ""

    def flush():
        nonlocal current
        if current:
            chunks.append(current)
            current = ""

    for line in text.splitlines(keepends=True):
        if len(line) > limit:
            flush()
            while len(line) > limit:
                chunks.append(line[:limit])
                line = line[limit:]
            current = line
            continue
        if current and len(current) + len(line) > limit:
            flush()
        current += line
    flush()
    return chunks or [text]


class Reporter:
    def __init__(self, platform, napcat, store, settings):
        self.platform, self.napcat, self.store, self.settings = (
            platform,
            napcat,
            store,
            settings,
        )
        self.failures = 0

    async def collect(self):
        # Separate baselines: a pre-start challenge 403 must not block announcements.
        notices = await self.platform.fetch_notice()
        self.store.ingest(
            "notices",
            [
                (
                    f"notice:{n.id}",
                    f"📢 新公告发布：\n标题：{n.title}\n{n.content}\n时间：{timestamp(n.published_at)}",
                )
                for n in notices
            ],
            self.settings.target_groups,
            self.settings.replay_history,
        )
        teams = await self.platform.fetch_scoreboard(force=True)
        challenges = await self.platform.fetch_challenges(force=True)
        self.store.ingest(
            "blood",
            blood_events(teams, challenges),
            self.settings.target_groups,
            self.settings.replay_history,
        )
        # Hammer feedback is admin-only and pushes to the organiser groups once per state.
        if self.settings.hammer_push_enabled and self.settings.operator_groups:
            try:
                sessions = await self.platform.fetch_hammer_sessions()
                self.store.ingest(
                    "hammer",
                    hammer_events(sessions, challenges),
                    self.settings.operator_groups,
                    self.settings.replay_history,
                )
            except PlatformError as exc:
                logging.warning("Hammer polling failed (%s)", exc)
        # ret2shell has no public durable hint feed; don't infer hints from updated_at.

    async def deliver(self):
        if not self.napcat.connected:
            return
        groups = tuple(
            dict.fromkeys(
                self.settings.target_groups
                + self.settings.match_groups
                + self.settings.operator_groups
            )
        )
        for key, group, text in self.store.pending(groups):
            try:
                await self._deliver(group, text)
            except NapcatError:
                logging.warning("NapCat delivery not acknowledged; retained in outbox")
                break
            self.store.mark_sent(key, group)

    async def _deliver(self, group, text):
        """Long bodies go out as a merged forward record instead of one huge message."""
        if len(text) <= FORWARD_THRESHOLD:
            await self.napcat.send_group_msg(group, text)
            return
        # A fixed uin is enough: the node author is a label, not a real account.
        nodes = [
            {
                "type": "node",
                "data": {"uin": "10001", "nickname": "战地记者", "content": chunk},
            }
            for chunk in split_message(text)
        ]
        await self.napcat.send_group_forward_msg(group, nodes)

    async def run(self):
        while True:
            delay = self.settings.poll_interval
            try:
                await self.collect()
                self.failures = 0
            except PlatformError as exc:
                self.failures += 1
                delay = max(
                    exc.retry_after,
                    min(300, self.settings.poll_interval * 2 ** min(self.failures, 4)),
                )
                logging.warning("Polling failed (%s); retry in %.0fs", exc, delay)
            except Exception:
                self.failures += 1
                delay = 60
                logging.exception("Unexpected polling error")
            await self.deliver()
            await asyncio.sleep(delay + random.uniform(0, delay * 0.1))
