"""Prefix-based command registry, matching A1CTF-Journalist's layout."""

import inspect
import logging

from ret2shell.exception import PlatformError

from .handlers import CommandHandlers


class Router:
    def __init__(self, platform, napcat=None, store=None, settings=None, *prefixes):
        self.platform = platform
        self.napcat = napcat
        self.store = store
        self.settings = settings
        self.prefixes = prefixes or ("!!", "！！")
        self.handlers = {}
        commands = CommandHandlers(platform, napcat, store, settings)
        for names, handler in [
            (("help", "h"), commands.help),
            (("rank", "r"), commands.rank),
            (("challenge", "c"), commands.challenge),
            (("team", "t"), commands.team),
            (("bind", "b"), commands.bind),
            (("query", "q"), commands.query),
            (("about",), commands.about),
        ]:
            self.register(*names)(
                lambda params, context, fn=handler: fn(params, context)
            )

    def register(self, *commands):
        if any(command in self.handlers for command in commands):
            raise KeyError("Command already registered")

        def decorate(handler):
            for command in commands:
                self.handlers[command] = handler
            return handler

        return decorate

    async def feed(self, text, context=None):
        text = text.strip()
        prefix = next((p for p in self.prefixes if text.startswith(p)), None)
        if prefix is None:
            return None
        parts = text[len(prefix) :].split(maxsplit=1)
        if not parts:
            return None
        handler = self.handlers.get(parts[0].lower())
        if handler is None:
            return None
        try:
            result = handler(parts[1].strip() if len(parts) > 1 else "", context or {})
            return await result if inspect.isawaitable(result) else result
        except PlatformError as exc:
            logging.warning("Command platform request failed: %s", exc)
            if exc.not_started:
                return "比赛还未开始，请稍安勿躁"
            return "平台数据暂不可用，请稍后再试（或联系管理员检查权限/认证）。"
