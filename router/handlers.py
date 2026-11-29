"""A1CTF-Journalist compatible command vocabulary."""

from context.constant import ABOUT_MSG, HELP_MSG, RANK_MAPPING
from ret2shell.client import solve_counts


class CommandHandlers:
    def __init__(self, platform):
        self.platform = platform

    def help(self, params):
        return HELP_MSG

    def about(self, params):
        return ABOUT_MSG

    def timestamp(self, key):
        return "\n上次更新时间：" + self.platform.updated[key].strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )

    async def rank(self, params):
        try:
            if ":" in params:
                a, b = params.split(":")
                start, end = int(a), int(b)
            else:
                start, end = 1, int(params or "10")
            if start < 1 or end < start or end - start + 1 > 50:
                raise ValueError
        except ValueError:
            return "参数错误：使用 !!rank N 或 !!rank start:end；范围须为正整数，一次最多50名。"
        teams = await self.platform.fetch_scoreboard()
        rows = teams[start - 1 : end]
        if not rows:
            return "该范围暂无队伍。"
        return (
            f"排行榜第 {start}–{min(end, len(teams))} 名：\n"
            + "\n".join(
                f"{RANK_MAPPING.get(i, str(i))} {t.label} - {t.score:g} pts"
                for i, t in enumerate(rows, start)
            )
            + self.timestamp("scoreboard")
        )

    async def challenge(self, params):
        if not params:
            return "使用 !!challenge all 或 !!challenge 关键词。"
        challenges = await self.platform.fetch_challenges()
        teams = await self.platform.fetch_scoreboard()
        counts = solve_counts(teams)
        matches = [
            c
            for c in challenges
            if params.lower() == "all" or params.lower() in c.name.lower()
        ]
        if not matches:
            return f"未找到匹配「{params}」的题目。"
        return (
            "题目列表：\n"
            + "\n".join(
                f"[{c.category}] {c.name}: {c.score:g} pts ({counts[c.id]} 队解出)"
                for c in matches[:50]
            )
            + ("\n仅显示前50题，请用关键词筛选。" if len(matches) > 50 else "")
            + "\n解出队数基于公开排行榜，不含隐藏/封禁队伍。"
            + self.timestamp("challenges")
        )

    async def team(self, params):
        if not params:
            return (
                "请提供完整队伍名，例如 !!team Team A；重名时用 !!team 名称#00000a 指定"
            )
        teams = await self.platform.fetch_scoreboard()
        name, sep, raw_id = params.partition("#")
        name = name.strip().casefold()
        team_id = None
        if sep:
            try:
                team_id = int(raw_id.strip().lower().removeprefix("0x"), 16)
            except ValueError:
                return "队伍 ID 需为十六进制，例如 !!team 名称#00000a"
        matches = [
            t
            for t in teams
            if (not name or t.name.casefold() == name)
            and (team_id is None or t.id == team_id)
        ]
        if not matches:
            return f"未找到队伍「{params}」"
        if len(matches) > 1:
            # ret2shell allows duplicate team names; the hex id disambiguates them.
            return "找到多个同名队伍，请用 名称#ID 指定：\n" + "\n".join(
                f"- {t.label} ({t.score:g} pts)" for t in matches[:10]
            )
        team = matches[0]
        solves = await self.platform.fetch_team_solves(team.id)
        challenges = {c.id: c for c in await self.platform.fetch_challenges()}
        rows = []
        for solve in solves[:50]:
            c = challenges.get(solve["challenge_id"])
            challenge_name = solve.get("challenge_name") or (
                c.name if c else str(solve["challenge_id"])
            )
            rows.append(
                f"- [{c.category if c else '未知类别'}] {challenge_name} ({solve.get('score', '?')} pts，当前题分)"
            )
        return (
            f"队伍 {team.label} 当前得分：{team.score:g} pts\n解题情况：\n"
            + ("\n".join(rows) or "暂无解题")
            + ("\n仅显示前50条。" if len(solves) > 50 else "")
        )
