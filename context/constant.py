HELP_TITLE = "===== Ret2Shell 战地记者 ====="
BASE_HELP = (
    "!!help / !!h：帮助",
    "!!rank / !!r [N 或 start:end]：排行榜（默认前10，最多50）",
    "!!challenge / !!c all 或 关键词：题目当前分数与公开榜解出队数",
    "!!team / !!t 队伍名称：队伍分数和解题详情",
    "!!bind / !!b <身份识别码> <学号>：绑定平台账号并获取 flag",
)
QUERY_HELP = "!!query / !!q <学号 / QQ / 账号>：查询绑定信息"


def help_message(with_query=True):
    """The contestant groups never see !!query."""
    lines = [HELP_TITLE, *BASE_HELP]
    if with_query:
        lines.append(QUERY_HELP)
    lines.append("!!about：关于")
    return "\n" + "\n".join(lines)


RANK_MAPPING = {1: "🥇", 2: "🥈", 3: "🥉"}
ABOUT_MSG = "Ret2Shell-Journalist：基于 NapCat / OneBot v11 的 ret2shell 比赛战地记者。\n设计参考 GamerNoTitle/A1CTF-Journalist。"
