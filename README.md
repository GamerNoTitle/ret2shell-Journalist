# Ret2Shell-Journalist

ret2shell 比赛战地记者！一个监听 ret2shell 平台比赛公告、三血和锤子反馈并发送到 QQ 群的自走步兵

## 前置条件

- 一个已接入 [NapCat](https://napcat.napneko.icu/) 的 QQ 号，且机器人已加入目标群
- 一个 [ret2shell](https://github.com/ret2shell/ret2shell) 的已验证参赛账号；推送锤子反馈还需要该场比赛的管理员账号
- 源码运行需要 Python **3.14+** 和 [uv](https://docs.astral.sh/uv/)

## 快速开始

### Docker

```bash
$ git clone https://github.com/GamerNoTitle/ret2shell-Journalist.git
$ cd ret2shell-Journalist
$ cp .example.env .env
$ vim .env
$ docker build . -t gamernotitle/ret2shell-journalist
$ docker run -d --name ret2shell-journalist \
  --env-file .env -e HOST=0.0.0.0 \
  -p 8000:8000 -v "$PWD/data:/app/data" \
  --restart unless-stopped gamernotitle/ret2shell-journalist
```

### 源码启动

复制一份 `.example.env` 并命名为 `.env`，填写里面的配置：

```bash
$ cp .example.env .env
$ vim .env
$ uv sync --frozen
$ uv run main.py
```

`PLATFORM_URL` 填站点根地址，例如 `https://ctf.example.com`；比赛 ID 是比赛页面 URL 里的数字，例如 `https://ctf.example.com/games/3/info` 对应 `3`。

### 配置

| 变量名 | 说明 | 默认值 |
| --- | --- | --- |
| `PLATFORM_URL` | ret2shell 平台根 URL | — |
| `PLATFORM_LISTENING_GAME_ID` | 监听的比赛 ID | — |
| `PLATFORM_API_PATH` | REST API 前缀 | `/api` |
| `PLATFORM_USERNAME` / `PLATFORM_PASSWORD` | Basic 认证的账号和密码 | — |
| `PLATFORM_TOKEN` | 用户 Bearer token，可代替账号密码 | — |
| `MATCH_GROUP` | 选手群，`!!bind` 仅在这些群生效 | — |
| `OPERATOR_GROUP` | 主办方群，`!!query` 和锤子推送只发到这里 | — |
| `TARGET_GROUPS` | 监听群列表；留空则取 `MATCH_GROUP + OPERATOR_GROUP` | 由后两者推导 |
| `FLAG` | 绑定成功后返回的 flag 模板，例如 `flag{xxxxxxxx}` | — |
| `LEET_KEY` | 与题目一致的 LEET 密钥 | — |
| `STUDENT_MIN_YEAR` / `STUDENT_MAX_YEAR` | 入学年份范围，两位数 | `21` / `26` |
| `HAMMER_PUSH_ENABLED` | 为 `1` 时把锤子反馈推送到 `OPERATOR_GROUP` | `0` |
| `NAPCAT_TOKEN` | NapCat WebSocket 客户端 token | 空（不校验） |
| `HOST` / `PORT` | 监听地址和端口 | `127.0.0.1` / `8000` |
| `POLL_INTERVAL` | 轮询间隔秒数，最少 5 秒 | `30` |
| `CACHE_TTL` | 指令查询缓存秒数，`0` 关闭 | `15` |
| `STATE_FILE` | SQLite 状态文件 | `data/notices.sqlite3` |
| `REPLAY_HISTORY` | 首次建立数据源基线时是否补发历史 | `false` |

- 群号可以写成 JSON 数组（`["114514"]`），也可以写成逗号分隔（`114514,1919810`）。
- 认证使用 `PLATFORM_USERNAME` + `PLATFORM_PASSWORD`（HTTP Basic）或者 `PLATFORM_TOKEN`（用户 Bearer）。登录响应头 `Set-Token` 里的轮换 token 会自动保存到状态库，之后优先使用。
- 比赛自身的 event token 不是用户 Bearer，不能用于 REST 认证。
- `!!bind` 的学号与 flag 行为见下方说明。

## 对接 NapCat

在 NapCat 的网络配置中新建一个 **WebSocket 客户端（反向 WS）**：

- URL：`ws://机器人服务地址:8000/ws`
- Token：与 `NAPCAT_TOKEN` 一致
- 消息格式：推荐 **array**，也支持字符串格式的纯文本指令
- 启用客户端并保存

本地同机使用 `ws://127.0.0.1:8000/ws`；跨机器时设置 `HOST=0.0.0.0` 并开放对应端口。

`GET /health` 返回服务存活状态和 `napcat_connected`。

## 指令

支持 `!!` 和 `！！` 前缀，仅处理 `TARGET_GROUPS` 中的群消息，回复会引用原消息并 @ 提问者。

| 指令 | 用法 |
| --- | --- |
| `!!help` / `!!h` | 查看帮助 |
| `!!rank` / `!!r` | 默认前 10 名；`!!r 20` 获取前 20；`!!r 5:15` 获取第 5 到 15 名，一次最多 50 名 |
| `!!challenge` / `!!c` | `!!c all` 获取全部题目；`!!c web` 按题目名不区分大小写包含匹配；显示当前分数和公开榜解出队数 |
| `!!team` / `!!t` | 按完整队伍名查询分数和解题详情；重名时用 `!!team 队伍名#00000a` 指定 |
| `!!bind` / `!!b` | `!!bind <身份识别码> <学号>`：绑定平台账号并获取 flag，仅选手群可用 |
| `!!query` / `!!q` | `!!query <学号 / QQ / 平台账号 / 昵称>`：查询绑定信息，仅主办方群可用 |
| `!!about` | 查看项目信息 |

## 身份绑定与 flag

`!!bind <身份识别码> <学号>` 把学号、QQ 号和平台账号三者绑定在一起：

- **身份识别码**来自 ret2shell 平台：点击右上角头像 → Identity Code 获取十六进制串（如 `1a2b3c`）。服务端用 `GET /api/account/query?code=<十进制>` 兑换用户信息，该码一次性有效。
- **学号规则**（均为 10 位）：
  - 本科生：`31`/`32` + 两位入学年份 + 六位数字，末段范围 `000001`–`020000`，例如 `3124004333`
  - 研究生：`211` + 两位入学年份 + 五位数字，例如 `2112400433`
  - 入学年份须在 `STUDENT_MIN_YEAR`–`STUDENT_MAX_YEAR` 之间；不符合规则会返回「绑定失败，请检查学号格式或联系管理员」
- 学号、QQ 和平台账号均唯一，任一冲突都会拒绝绑定；三者完全一致的重复绑定会直接再返回一次 flag。
- 配置 `FLAG` 和 `LEET_KEY` 后，flag 正文按平台用户 ID 做 LEET 编码（与 `Challenge-DNSMaster` 的 `leet_encode` 同一套 XTEA 加变体表），每个人的 flag 都不同且可复算；未配置 `LEET_KEY` 时原样返回模板。
- 绑定成功会在选手群回复「绑定成功，请查收你的奖品：flag{...}」，同时向 `OPERATOR_GROUP` 推送一条不含 flag 的绑定通知。
- `!!query` 的查询结果格式：

```text
查询结果：<查询条件>

学号：3124004333
QQ 号：555
平台账号：luminoria#000003
绑定时间：2026-11-30 11:45:40
```

平台账号后的 `#000003` 是平台用户 ID，六位大写十六进制、左侧补零。

## 锤子反馈推送

设置 `HAMMER_PUSH_ENABLED=1` 后，bot 每轮读取 `GET /api/game/{id}/chat/admin`，把新增的锤子反馈推送到 `OPERATOR_GROUP`：

```text
🔨 锤子反馈 · 队伍 Xuanna024 / 题目 pth_attack (Pwn/Reverse)
时间：2026-01-14 14:45:00
<选手最后一条反馈>
```

- 只推送选手的反馈：会话状态变化时拉取 `GET /api/game/{id}/chat/admin/session` 详情，取时间最新的一条；`is_admin=true` 的管理员回复只记录状态，不推送。
- 事件键由 `team_id + challenge_id + last_active_at + 消息摘要` 组成，写入 SQLite 去重，同一状态重启后也不会重发。
- 首次启动只建立基线，不补发已有反馈。
- 只有 `OPERATOR_GROUP` 会收到锤子反馈，选手群看不到。
- 该接口需要比赛管理员账号；无权限时只记一条 warning，不影响公告和三血采集。
- 题目名后的括号是该题在平台上的全部标签，从题目列表缓存获取；题目不在当前列表时退回接口自带的题名。

## 实现说明

- **公告**：`GET /api/game/{id}/notification`，按公告 ID 去重。
- **排行榜**：`GET /api/game/{id}/team?min_state=3&order=score&asc=false&page=1&page_size=100`，自动分页拉取全部队伍；`history[].blood_state` 为 1/2/3 时生成首/二/三血播报，按队伍 + 题目 + 血类型去重。
- **题目**：`GET /api/game/{id}/challenge` 一次返回全部题目。
- **队伍解题**：`GET /api/game/{id}/team/{team_id}/solve`，返回的 `score` 是题目当前分数。
- 公告、三血、锤子各自建立初始基线；首次启动不会广播历史，之后把 `REPLAY_HISTORY` 改为 `true` 也不会重播已见过的事件。
- 使用 REST 轮询，默认间隔 30 秒；失败按指数退避重试，最长约 5 分钟。
- 通知与发送队列持久化在 `STATE_FILE`：按群记录发送状态，NapCat ACK 后才标记已发送，离线保留、重启后继续发送。
- 超过 3000 字符的公告或锤子反馈自动改用合并转发，按行切成不超过 2000 字符的节点，以固定 `uin=10001`、「锤子」署名发出；指令回复仍为单条普通消息。
- 公告按纯文本发送，不渲染 Markdown/HTML；同 ID 公告编辑不会重新播报。

## 开发

```bash
$ uv run ruff check .
$ uv run pytest -q
```

## Credit

- [ret2shell](https://github.com/ret2shell/ret2shell)
- [NapCat](https://napcat.napneko.icu/)
- [A1CTF-Journalist](https://github.com/GamerNoTitle/A1CTF-Journalist)

## Other

基于 [A1CTF-Journalist](https://github.com/GamerNoTitle/A1CTF-Journalist) 的指令和通知设计改写，适配 ret2shell 的 REST API。
