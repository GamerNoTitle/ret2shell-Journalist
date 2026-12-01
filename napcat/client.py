"""Single-connection async reverse OneBot v11 transport.

The FastAPI handler must be the only websocket reader. Feed received JSON to
``handle_response`` and run commands that await ACKs in separate tasks, rather
than blocking that reader. Always call ``disconnect(websocket)`` in its finally
block; identity checking makes a late cleanup of an old socket harmless.
"""

import asyncio
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from .exception import NapcatError

if TYPE_CHECKING:
    from fastapi import WebSocket


class NapcatClient:
    def __init__(self, timeout: float = 10.0) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        self.timeout = timeout
        self._websocket: WebSocket | None = None
        self._send_lock = asyncio.Lock()
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}

    @property
    def connected(self) -> bool:
        return self._websocket is not None

    async def connect(self, websocket: WebSocket) -> bool:
        """Accept one socket; reject a second with close code 1008."""
        async with self._send_lock:
            if self._websocket is not None:
                await websocket.close(code=1008)
                return False
            await websocket.accept()
            self._websocket = websocket
            return True

    def disconnect(self, websocket: WebSocket) -> None:
        """Forget this socket and reject its pending requests; do not close it."""
        if self._websocket is not websocket:
            return
        self._websocket = None
        pending, self._pending = self._pending, {}
        for future in pending.values():
            if not future.done():
                future.set_exception(NapcatError("NapCat disconnected"))

    def handle_response(self, data: Any) -> bool:
        """Resolve a matching echo ACK, returning False for events/unknown echoes."""
        if not isinstance(data, dict):
            return False
        echo = data.get("echo")
        if not isinstance(echo, str):
            return False
        future = self._pending.get(echo)
        if future is None or future.done():
            return False
        if data.get("status") != "ok" or data.get("retcode") != 0:
            future.set_exception(
                NapcatError(
                    f"NapCat action failed: status={data.get('status')!r}, "
                    f"retcode={data.get('retcode')!r}, "
                    f"message={data.get('message', data.get('wording', ''))!r}"
                )
            )
        else:
            future.set_result(data)
        return True

    async def _send(
        self,
        action: str,
        params: dict[str, Any],
        message: list | str | None = None,
    ) -> dict[str, Any]:
        """Send one OneBot action and return its successful ACK.

        Sends are serialized, but ACK waits are concurrent. The timeout starts
        after the send completes. Cancellation/timeout always removes the echo.
        """
        if message is not None and not isinstance(message, (list, str)):
            raise TypeError("message must be a list of segments or a string")
        # Literal platform content must not be parsed as CQ actions/mentions.
        if isinstance(message, str):
            payload_message = [{"type": "text", "data": {"text": message}}]
        else:
            payload_message = message
        echo = uuid4().hex
        future = asyncio.get_running_loop().create_future()
        try:
            async with self._send_lock:
                websocket = self._websocket
                if websocket is None:
                    raise NapcatError("NapCat is not connected")
                self._pending[echo] = future
                try:
                    await websocket.send_json(
                        {
                            "action": action,
                            "params": {
                                **params,
                                **(
                                    {"message": payload_message}
                                    if message is not None
                                    else {}
                                ),
                            },
                            "echo": echo,
                        }
                    )
                except Exception as exc:
                    self.disconnect(websocket)
                    raise NapcatError("Failed to send NapCat action") from exc
            try:
                return await asyncio.wait_for(future, timeout=self.timeout)
            except TimeoutError as exc:
                raise NapcatError("Timed out waiting for NapCat ACK") from exc
        finally:
            self._pending.pop(echo, None)
            if not future.done():
                future.cancel()
            elif not future.cancelled():
                # Sending/cancellation can bypass awaiting a disconnect exception.
                future.exception()

    async def send_group_msg(
        self, group_id: int | str, message: list | str
    ) -> dict[str, Any]:
        return await self._send("send_group_msg", {"group_id": group_id}, message)

    async def send_private_msg(
        self, user_id: int | str, message: list | str
    ) -> dict[str, Any]:
        return await self._send("send_private_msg", {"user_id": user_id}, message)

    async def get_login_info(self) -> dict[str, Any]:
        ack = await self._send("get_login_info", {})
        data = ack.get("data")
        if not isinstance(data, dict):
            raise NapcatError("get_login_info returned no data")
        return data

    async def send_group_forward_msg(
        self, group_id: int | str, messages: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Send a merged-forward record; nodes are {"type":"node","data":{uin,nickname,content}}."""
        return await self._send(
            "send_group_forward_msg", {"group_id": group_id, "messages": messages}
        )
