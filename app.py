import asyncio
import hmac
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from context.config import Settings
from napcat import NapcatClient, NapcatError
from ret2shell.client import PlatformClient
from router import Router
from storage import NoticeStorage
from utils.logger import configure_logging
from utils.reporter import Reporter


def message_text(message):
    if isinstance(message, str):
        return message
    if isinstance(message, list):
        return "".join(
            s["data"]["text"]
            for s in message
            if isinstance(s, dict)
            and s.get("type") == "text"
            and isinstance(s.get("data"), dict)
            and isinstance(s["data"].get("text"), str)
        )
    return ""


def create_app(settings=None):
    @asynccontextmanager
    async def lifespan(app):
        cfg = settings or Settings.from_env()
        store = NoticeStorage(
            cfg.state_file, f"{cfg.platform_url}{cfg.api_path}:game:{cfg.game_id}"
        )
        platform = PlatformClient(cfg, store)
        napcat = NapcatClient()
        app.state.settings = cfg
        app.state.napcat = napcat
        app.state.router = Router(platform, napcat, store, cfg)
        reporter = Reporter(platform, napcat, store, cfg)
        task = asyncio.create_task(reporter.run())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await platform.close()
            store.close()

    application = FastAPI(title="Ret2Shell-Journalist", lifespan=lifespan)

    @application.get("/health")
    async def health():
        return {"status": "ok", "napcat_connected": application.state.napcat.connected}

    @application.websocket("/ws")
    async def websocket(ws: WebSocket):
        cfg, client = application.state.settings, application.state.napcat
        supplied = ws.headers.get("authorization", "")
        token = (
            supplied[7:]
            if supplied.lower().startswith("bearer ")
            else ws.query_params.get("access_token", "")
        )
        if cfg.napcat_token and not hmac.compare_digest(token, cfg.napcat_token):
            await ws.close(code=1008)
            return
        if not await client.connect(ws):
            return
        tasks = set()
        seen = set()

        async def respond(data):
            try:
                result = await application.state.router.feed(
                    message_text(data.get("message")),
                    {
                        "group_id": data["group_id"],
                        "user_id": data["user_id"],
                        "message_id": data["message_id"],
                    },
                )
                if result:
                    await client.send_group_msg(
                        data["group_id"],
                        [
                            {"type": "reply", "data": {"id": str(data["message_id"])}},
                            {"type": "at", "data": {"qq": str(data["user_id"])}},
                            {"type": "text", "data": {"text": "\n" + result[:3500]}},
                        ],
                    )
            except NapcatError:
                logging.warning("Command reply not acknowledged")
            except Exception:
                logging.exception("Command handler failed")

        try:
            while True:
                data = await ws.receive_json()
                if not isinstance(data, dict):
                    continue
                if client.handle_response(data):
                    continue
                if (
                    data.get("post_type") != "message"
                    or data.get("message_type") != "group"
                ):
                    continue
                if data.get("group_id") not in cfg.target_groups or data.get(
                    "user_id"
                ) == data.get("self_id"):
                    continue
                if not all(
                    isinstance(data.get(k), int)
                    for k in ("group_id", "message_id", "user_id")
                ):
                    continue
                key = (data["group_id"], data["message_id"])
                if key in seen or len(tasks) >= 8:
                    continue
                if (
                    not message_text(data.get("message"))
                    .strip()
                    .startswith(("!!", "！！"))
                ):
                    continue
                if len(seen) >= 2048:
                    seen.clear()
                seen.add(key)
                task = asyncio.create_task(respond(data))
                tasks.add(task)
                task.add_done_callback(tasks.discard)
        except WebSocketDisconnect, ValueError:
            pass
        finally:
            client.disconnect(ws)
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

    return application


APPLICATION = create_app()


def main():
    import uvicorn

    configure_logging()
    settings = Settings.from_env()
    uvicorn.run(
        create_app(settings), host=settings.host, port=settings.port, ws="websockets"
    )


if __name__ == "__main__":
    main()
