# Ret2Shell-Journalist

ret2shell 比赛战地记者：基于 NapCat / OneBot v11 的 QQ 群 bot。仿照 [A1CTF-Journalist](https://github.com/GamerNoTitle/A1CTF-Journalist) 的反向 WebSocket、指令和通知设计，适配 [ret2shell](https://github.com/ret2shell/ret2shell) 的实际 REST API。

本项目**不包含、不安装、不启动 NapCat 实例**。只提供 bot 服务及 OneBot 通信接口，连接你已有的 NapCat 实例；Docker 镜像也只运行 bot。

## 功能

- 比赛新公告、首/二/三血定时播报到**所有目标群**。
- 排行榜、题目当前分数、队伍解题查询；支持 `!!` 和 `！！`。
- 全排行榜分页获取（每页100），不只监听前100名。
- SQLite 持久化去重及按群发送队列：NapCat 成功 ACK 后才标记已发送；离线保留、重启继续发送。
- 首次运行默认建立基线，不刷屏广播历史；支持显式重播。
- NapCat token 校验、HTTP 超时、失败退避、短期查询缓存、Bearer 自动轮换。

## 前置条件

- Python **3.14+**、[uv](https://docs.astral.sh/uv/)。
- 已登录 QQ 的 [NapCat](https://napcat.napneko.icu/)，机器人已加入目标群。
- 可访问目标比赛的 ret2shell **已验证参赛账号**。正常比赛需队伍通过审核；题目接口还可能要求完成邮箱验证。推荐专用普通参赛账号，不需要管理员权限。

## 快速开始

复制 [配置模板](<.example.env>) 为 `.env`，填写平台、认证、比赛 ID、群号和 NapCat token：

```bash
cp .example.env .env
uv sync --frozen
uv run main.py
```

也可 `uv run app.py`。`PLATFORM_URL` 填站点根地址，例如 `https://ctf.example.com`；比赛 ID 为比赛页面 URL 内的数字。

### 配置

| 环境变量 | 说明 | 默认值 |
| --- | --- | --- |
| `PLATFORM_URL` | 平台根 URL，必填 | — |
| `PLATFORM_API_PATH` | REST 前缀，可适配自定义部署 | `/api` |
| `PLATFORM_LISTENING_GAME_ID` | 比赛数字 ID，必填 | — |
| `PLATFORM_USERNAME` / `PLATFORM_PASSWORD` | Basic 认证的账号/密码 | — |
| `PLATFORM_TOKEN` | 用户 Bearer token，可代替账号/密码 | — |
| `TARGET_GROUPS` | 监听群号，逗号分隔或 JSON 数组；留空则取 `MATCH_GROUP + OPERATOR_GROUP` | 由后两者推导 |
| `MATCH_GROUP` | 选手群，`!!bind` 仅在这些人群生效 | — |
| `OPERATOR_GROUP` | 主办方群，`!!query` 仅在此群生效 | — |
| `FLAG` | 绑定成功后返回的 flag 模板，如 `flag{xxxxxxxx}` | — |
| `LEET_KEY` | 与题目一致的 LEET 密钥；flag 正文按平台用户 ID 编码 | — |
| `STUDENT_MIN_YEAR` / `STUDENT_MAX_YEAR` | 入学年份的最大最小值，使用两位数年份，本科与研究生共用 | `21` / `26` |
| `HAMMER_PUSH_ENABLED` | `1` 时把选手的锤子反馈推送到 `OPERATOR_GROUP` | `0` |
| `NAPCAT_TOKEN` | NapCat WebSocket 客户端 token，强烈建议设置 | 空（不校验） |
| `HOST` / `PORT` | 监听地址/端口 | `127.0.0.1` / `8000` |
| `POLL_INTERVAL` | 轮询间隔秒，最少5秒，失败最长退避约5分钟 | `30` |
| `CACHE_TTL` | 指令缓存秒，0关闭 | `15` |
| `STATE_FILE` | SQLite 状态/发送队列/轮换 token 文件 | `data/notices.sqlite3` |
| `REPLAY_HISTORY` | 首次建立对应数据源基线时是否推送历史 | `false` |

**认证差异：**当前参考 ret2shell 源码支持 HTTP Basic 与用户 Bearer，不支持 A1CTF Cookie 登录或原生 API key。Basic 不需要实现验证码登录流程。用户 Bearer token 是登录后 `Set-Token` 响应头中的 token，后续轮换 token 自动保存在状态库。**比赛自身 event token 不是用户 Bearer，不能用于 REST。**已存 token 优先于环境 token；若 token 失效（401），停止程序，备份并移除状态库后使用新 token 或 Basic 重新启动（这会重建基线）。状态库包含敏感 token，请勿上传；文件创建时权限设为 `0600`。

### 对接 NapCat

在 NapCat 网络配置中新建 **WebSocket 客户端（反向 WS）**：

- URL：`ws://机器人服务地址:8000/ws`
- token：与 `NAPCAT_TOKEN` 一致。
- 消息格式：推荐 **array**；也接受字符串格式纯文本指令。
- 启用客户端并保存。

本地同机可用 `ws://127.0.0.1:8000/ws`；跨机器需设置 `HOST=0.0.0.0` 并放通端口。容器里的 `127.0.0.1` 指容器自己，不是宿主机。跨公网请使用反向代理 TLS (`wss://`) 且设置 token，不要裸露无认证端口。仅支持一个活动 NapCat 连接，第二个连接会被拒绝。

`GET /health` 返回服务存活和 `napcat_connected`；它不代表平台认证或数据获取成功，请结合日志检查。心跳和 action ACK 不会当作聊天消息。

## 指令

| 指令 | 用法 |
| --- | --- |
| `!!help` / `!!h` | 查看帮助 |
| `!!rank` / `!!r` | 默认前10名；`!!r 20` 前20；`!!r 5:15` 第5至15名；一次最多50名 |
| `!!challenge` / `!!c` | `!!c all` 全部题目；`!!c web` 按名称不区分大小写包含匹配；最多显示50题 |
| `!!team` / `!!t` | 完整队伍名（不区分大小写），支持空格；平台允许重名，用界面上的 `名称#ID` 指定，如 `!!team 哈哈#00000a` |
| `!!bind` / `!!b` | `!!bind <身份识别码> <学号>`：绑定平台账号并获取 flag |
| `!!query` / `!!q` | `!!query <学号 / QQ / 账号 / 昵称>`：查询绑定信息，仅主办方群（选手群的 `!!help` 不会显示这一条） |
| `!!about` | 项目简介 |

仅处理 `TARGET_GROUPS` 中的群消息；私聊、机器人自己的消息、非指令不会回应。回复引用原消息并 @ 提问者。

## 身份绑定与 flag

`!!bind <身份识别码> <学号>` 把「学号 + QQ 号 + 平台账号」三者绑定：

- **身份识别码**来自平台：点击右上角头像 → Identity Code，得到十六进制串（如 `1a2b3c`）。服务端用 `GET {API}/account/query?code=<十进制>` 兑换用户信息；该码一次性有效，兑换后即失效。
- **学号规则**（两者都是 10 位）：
  - 本科生：`31` / `32` + 入学年份（`STUDENT_MIN_YEAR`–`STUDENT_MAX_YEAR`）+ 六位数字，末段须在 `000001`–`020000`，例如 `3124004333`
  - 研究生：`211` + 同一年份区间 + 五位数字，末段不限，例如 `2112400433`
  - 不符合任一规则时回「绑定失败，请检查学号格式或联系管理员」，不会写入绑定。
- 校验通过后写入 SQLite：学号唯一、QQ 唯一、平台账号唯一，任一冲突都会拒绝。
- 学号、QQ、平台账号三者与已有记录完全一致时视为重复绑定：不写库、不重复推送通知，直接把「你已经完成了绑定，这是你的奖品：flag{...}」再回一次。
- **flag 直接在群里返回**：`@某人 绑定成功，请查收你的奖品：flag{...}`；同时只向 `OPERATOR_GROUP` 推送一条不含 flag 的绑定通知，选手群不再收到额外推送。
- **flag 正文做 LEET 编码**：配置 `LEET_KEY` 后，把 `FLAG` 模板 `flag{...}` 的正文按平台用户 ID 编码（与 `Challenge-DNSMaster` 的 `leet_encode` 完全同一套 XTEA 加变体表），因此每个人的 flag 都不同且可复算；未配置 `LEET_KEY` 时原样返回模板。
- `!!query` 只允许在 `OPERATOR_GROUP` 使用，按学号 / QQ / 平台账号 / 昵称模糊匹配，输出格式：

```text
查询结果：<查询条件>

学号：3124004333
QQ 号：555
平台账号：luminoria#000003
绑定时间：2026-11-30 11:45:40
```

平台账号后的 `#000003` 是平台用户 ID，六位、大写十六进制、左侧补零。

## 锤子反馈推送

`HAMMER_PUSH_ENABLED=1` 时，bot 每轮读取 `GET /api/game/{id}/chat/admin`（比赛管理员专用），把**新增**的锤子反馈推到 `OPERATOR_GROUP`：

```
🔨 锤子反馈 · 队伍 Xuanna024 / 题目 pth_attack (Pwn/Reverse)
时间：2026-01-14 14:45:00
<选手最后一条反馈>
```

- **只推一次**：事件键由 `team_id + challenge_id + last_active_at + 消息摘要` 组成，落库在 `events`/`deliveries` 表里；同一状态无论轮询多少次都不会重复推送，进程重启后也不会重发。
- 首次启动只建立基线，不补发已有反馈；要补发历史可临时把 `REPLAY_HISTORY` 设为 true。
- 只有 `OPERATOR_GROUP` 会收到；选手群看不到任何锤子内容。
- 账号必须是该场比赛管理员的账号，否则该接口 403，bot 只记一条 warning，不影响公告/三血采集。
- **只推选手的反馈**：会话状态变化时才拉一次 `session` 详情，取**时间最新**的那条（接口是最新在前，不能按下标取）；该条 `is_admin=true`（管理员回复）时只记状态、不推送。首次启动只建基线，不补发历史。
- 推送内容取会话详情里的最新选手消息，其余消息不逐条拉取，避免每个会话都发一次请求。
- 题目名后面的括号是该题在平台上的全部标签（如 `Profile (Web/Misc)`），从题目列表缓存里取；题目不在当前可见列表时退回锤子接口自带的题名。
- 超过 3000 字符的推送自动改为合并转发，节点按顺序切分，标题永远在第一段。

## Docker

```bash
docker build -t ret2shell-journalist .
docker run -d --name ret2shell-journalist \
  --env-file .env -e HOST=0.0.0.0 \
  -p 8000:8000 -v "$PWD/data:/app/data" \
  --restart unless-stopped ret2shell-journalist
```

挂载 `data` 目录以保留去重/发送队列。不要启动多个 worker/副本共用状态库：反向 WS 连接和 echo futures 保存在进程内。构建采用 [Dockerfile](<Dockerfile>) 与 [uv 锁文件](<uv.lock>)，不安装开发依赖。

## 平台适配说明及边界

实现依据本地 ret2shell 源码的以下结构，不修改平台、不提交 flag：

- `GET /api/game/{id}/notification`：公告数组，不是 `/bulletin`。
- `GET /api/game/{id}/team?min_state=3&order=score&asc=false&page=1&page_size=100`：`[teams,totalItems]`；队伍 `history[].blood_state` 为1/2/3时生成血播报。
- `GET /api/game/{id}/challenge`：无分页参数时全量返回 `[challenges,1]`，第二项是占位值。
- `GET /api/game/{id}/team/{team_id}/solve`：队伍已解题列表，返回的 `score` 是题目当前分数，不是历史获得分数。
- 平台界面队伍名后的 `#00000a` 是队伍在本场比赛的 ID，按小写十六进制、6 位补零显示；重名队伍靠它区分。

公告按 ID 去重，血按队伍/题目/血类型去重，各源分别建立初始基线。后续新增群只接收新增事件，不自动补发历史。第一次启动时即使 `REPLAY_HISTORY=false` 也会存已有事件；之后把开关改为 true 不会重播这些已见事件。

当前是 REST 轮询而非实时 event WebSocket；通常约30秒延迟。只播报公告及三血，**不把题目 `updated_at` 变化猜测为新提示**（公开 REST 没有持久化的新提示通知流）。题目解出数来自公开排行榜，仅计审核通过队伍，不含隐藏/封禁队伍；平台分页并非事务快照，竞争更新可在下轮对账。进行中比赛开赛前题目接口返回403，公告与排行榜仍可用；此时 `!!challenge` / `!!team` 等依赖题目的指令会提示「比赛还未开始，请稍安勿躁」而不是笼统的接口不可用。其他失败按指数退避重试。

发送保证为**至少一次**：NapCat 已送达但 ACK 丢失、或 ACK 后进程在落库前退出时，重试可能重复。失败发送保留队列；状态库不能随意删除。内容不做任何截断。腾讯客服 FAQ 称「暂没有字数限制」，但实际单条文本消息在 QQ 客户端/协议侧约 4500 字符量级就会被拒或截断，因此**超过 3000 字符的播报（公告、锤子反馈）自动改用合并转发**：按行切成不超过 2000 字符的节点，每个节点以固定 `uin=10001`、「锤子」署名发出，不受单条长度限制。指令回复仍是单条普通消息。公告内容按纯文本发送，不渲染 Markdown/HTML；同 ID 公告编辑不会重新播报。

## 开发验证

```bash
uv run ruff check .
uv run python -m compileall -q app.py main.py context ret2shell napcat router storage utils
# 本地测试目录按要求不纳入 Git commit
uv run pytest -q
```

本地测试覆盖 NapCat echo/ACK、超时/断连、多群发送持久化、真实 REST 响应结构和指令。未配置真实平台账号及 QQ 会话时，模拟集成测试不能代替线上联调。

## Credit

- [ret2shell](https://github.com/ret2shell/ret2shell)
- [NapCat](https://napcat.napneko.icu/)
