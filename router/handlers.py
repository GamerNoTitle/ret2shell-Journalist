"""A1CTF-Journalist compatible command vocabulary."""

import re
import time
from datetime import datetime

from context.constant import ABOUT_MSG, RANK_MAPPING, help_message
from ret2shell.client import solve_counts
from ret2shell.exception import PlatformError
from utils.leet import encode_flag

# Undergraduates: 31/32 + two-digit year + six digits (1..20000); graduates:
# 211 + two-digit year + five digits, both ten digits long.
UNDERGRAD_ID = re.compile(r"3[12]([0-9]{2})[0-9]{6}")
GRADUATE_ID = re.compile(r"211([0-9]{2})[0-9]{5}")
STUDENT_MAX = 20000


def valid_student_id(value, min_year=21, max_year=26):
    """Undergraduate 3124004333 or graduate 2112400433; anything else is rejected."""
    match = UNDERGRAD_ID.fullmatch(value)
    if match:
        year = int(match.group(1))
        return min_year <= year <= max_year and 1 <= int(value[4:]) <= STUDENT_MAX
    match = GRADUATE_ID.fullmatch(value)
    if match:
        year = int(match.group(1))
        return min_year <= year <= max_year
    return False


def stamp(seconds):
    return datetime.fromtimestamp(seconds).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def now():
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


class CommandHandlers:
    def __init__(self, platform, napcat=None, store=None, settings=None):
        self.platform = platform
        self.napcat = napcat
        self.store = store
        self.settings = settings

    def help(self, params, context):
        operator = bool(
            self.settings and context.get("group_id") in self.settings.operator_groups
        )
        return help_message(with_query=operator)

    def about(self, params, context):
        return ABOUT_MSG

    def timestamp(self, key):
        return "\n上次更新时间：" + self.platform.updated[key].strftime(
            "%Y-%m-%d %H:%M:%S %Z"
        )

    async def rank(self, params, context):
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

    async def challenge(self, params, context):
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
            + self.timestamp("challenges")
        )

    async def team(self, params, context):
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
                f"- [{c.category if c else '未知类别'}] {challenge_name} ({solve.get('score', '?')} pts)"
            )
        return (
            f"队伍 {team.label} 当前得分：{team.score:g} pts\n解题情况：\n"
            + ("\n".join(rows) or "暂无解题")
            + ("\n仅显示前50条。" if len(solves) > 50 else "")
        )

    async def bind(self, params, context):
        settings, store = self.settings, self.store
        group, qq = context.get("group_id"), context.get("user_id")
        if (
            settings is not None
            and settings.match_groups
            and group not in settings.match_groups
        ):
            return "!!bind 只能在选手群使用"
        if store is None or qq is None:
            return "绑定功能未启用"
        parts = params.split()
        if len(parts) != 2:
            return "用法：!!bind <身份识别码> <学号>"
        code, student = parts
        years = (
            (settings.student_min_year, settings.student_max_year)
            if settings is not None
            else (21, 26)
        )
        if not valid_student_id(student, *years):
            return "绑定失败，请检查学号格式或联系管理员"
        try:
            identity = await self.platform.resolve_identity(code)
        except PlatformError as exc:
            if exc.status == 404:
                return "身份识别码无效或已被使用，请在平台重新生成"
            raise
        platform_id = identity["id"]
        account = identity.get("account") or ""
        nickname = identity.get("nickname") or ""

        bound = store.binding(student)
        by_platform = store.binding_by_platform(platform_id)
        by_qq = store.binding_by_qq(qq)
        if bound and (bound[1] != qq or bound[2] != platform_id):
            return f"学号 {student} 已被其他 QQ 或平台账号绑定"
        if by_platform and (by_platform[0] != student or by_platform[1] != qq):
            return "该平台账号已绑定其他学号或 QQ"
        if by_qq and by_qq[0] != student:
            return "该 QQ 已绑定其他学号"

        flag = settings.flag if settings else ""
        reward = encode_flag(flag, settings.leet_key, platform_id) if flag else ""

        if bound:
            # Same student, QQ and platform account already recorded: resend the reward.
            if not reward:
                return "你已经完成了绑定，但未配置 FLAG"
            return f"你已经完成了绑定，这是你的奖品：{reward}"

        store.save_binding(
            student, qq, platform_id, account, nickname, int(time.time())
        )
        text = (
            f"🎓 身份绑定成功\n学号：{student}\nQQ：{qq}\n"
            f"平台账号：{account}（{nickname}）\n时间：{now()}"
        )
        # Only the organiser group is notified; the contestant group just gets the reply.
        notify = list(dict.fromkeys(settings.operator_groups if settings else ()))
        if notify:
            store.enqueue(f"bind:{student}:{qq}:{time.time_ns()}", text, notify)

        if not reward:
            return "绑定成功，但未配置 FLAG"
        return f"绑定成功，请查收你的奖品：{reward}"

    async def query(self, params, context):
        settings, store = self.settings, self.store
        if store is None:
            return "查询功能未启用"
        if settings is None or not settings.operator_groups:
            return "未配置 OPERATOR_GROUP，无法查询"
        if context.get("group_id") not in settings.operator_groups:
            return "!!query 只能在主办方群使用"
        keyword = params.strip()
        if not keyword:
            return "用法：!!query <学号 / QQ / 平台账号 / 昵称>"
        rows = store.search_bindings(keyword, 10)
        if not rows:
            return f"未找到匹配「{keyword}」的绑定"
        blocks = [
            "\n".join(
                (
                    f"学号：{student}",
                    f"QQ 号：{qq}",
                    f"平台账号：{account}#{platform_id:06X}",
                    f"绑定时间：{stamp(bound_at)}",
                )
            )
            for student, qq, platform_id, account, _nickname, bound_at in rows
        ]
        return f"查询结果：{keyword}\n\n" + "\n\n".join(blocks)
