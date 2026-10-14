"""A1CTF-Journalist compatible command vocabulary."""

import logging

from ret2platform import PlatformError, solve_counts

HELP_MSG = """Ret2Shell 战地记者
!!help / !!h：帮助
!!rank / !!r [N 或 start:end]：排行榜（默认前10，最多50）
!!challenge / !!c all 或 关键词：题目当前分数与公开榜解出队数
!!team / !!t 队伍名称：队伍分数和解题详情
!!about：关于
也支持全角前缀 ！！"""
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


class Router:
    def __init__(self, platform):
        self.platform = platform

    async def feed(self, text, context=None):
        text = text.strip()
        if not text.startswith(("!!", "！！")):
            return None
        parts = text[2:].split(maxsplit=1)
        if not parts:
            return None
        command, params = parts[0].lower(), parts[1].strip() if len(parts) > 1 else ""
        if command in {"h", "help"}:
            return HELP_MSG
        if command == "about":
            return "Ret2Shell-Journalist：基于 NapCat / OneBot v11 的 ret2shell 比赛战地记者。\n设计参考 GamerNoTitle/A1CTF-Journalist。"
        try:
            if command in {"r", "rank"}:
                return await self.rank(params)
            if command in {"c", "challenge"}:
                return await self.challenge(params)
            if command in {"t", "team"}:
                return await self.team(params)
        except PlatformError as exc:
            logging.warning("Command platform request failed: %s", exc)
            return "平台数据暂不可用，请稍后再试（或联系管理员检查权限/认证）。"
        return None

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
                f"{MEDALS.get(i, str(i))} {t.name} - {t.score:g} pts"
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
            return "请提供完整队伍名，例如 !!team Team A。"
        teams = await self.platform.fetch_scoreboard()
        team = next((t for t in teams if t.name.casefold() == params.casefold()), None)
        if not team:
            return f"未找到队伍「{params}」。"
        solves = await self.platform.fetch_team_solves(team.id)
        challenges = {c.id: c for c in await self.platform.fetch_challenges()}
        rows = []
        for solve in solves[:50]:
            c = challenges.get(solve["challenge_id"])
            name = solve.get("challenge_name") or (
                c.name if c else str(solve["challenge_id"])
            )
            rows.append(
                f"- [{c.category if c else '未知类别'}] {name} ({solve.get('score', '?')} pts，当前题分)"
            )
        return (
            f"队伍 {team.name} 当前得分：{team.score:g} pts\n解题情况：\n"
            + ("\n".join(rows) or "暂无解题")
            + ("\n仅显示前50条。" if len(solves) > 50 else "")
        )
