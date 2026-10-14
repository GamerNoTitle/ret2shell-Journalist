import asyncio
import logging
import random
from datetime import datetime

from napcat import NapcatError
from ret2platform import PlatformError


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
        # ret2shell has no public durable hint feed; don't infer hints from updated_at.

    async def deliver(self):
        if not self.napcat.connected:
            return
        for key, group, text in self.store.pending(self.settings.target_groups):
            try:
                await self.napcat.send_group_msg(group, text[:3500])
            except NapcatError:
                logging.warning("NapCat delivery not acknowledged; retained in outbox")
                break
            self.store.mark_sent(key, group)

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
