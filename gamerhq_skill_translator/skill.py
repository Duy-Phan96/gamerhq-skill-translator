"""Rules, language settings and storage of the translator channel.

The Skill never talks to Discord or to the translator service. The Host owns the command,
the buttons and the channel, asks this Skill what is allowed, and does the translating.
Message texts never appear in logs, errors or audit entries.
"""
from __future__ import annotations

import re
import time
from collections import OrderedDict
from collections.abc import Mapping
from copy import deepcopy
from typing import Any

from skill_runtime.contracts.capabilities import SkillCapability
from skill_runtime.contracts.lifecycle import SkillHealth
from skill_runtime.contracts.management import ManagementApiContract, ManagementConflictError
from skill_runtime.contracts.management_ui import (
    ManagementDocumentBinding, ManagementField, ManagementSection, ManagementUiSchema,
)
from skill_runtime.contracts.manifest import SkillManagementApis, SkillManifest

from .languages import CODES, FREQUENT, LANGUAGES
from .words import BLOCKED_ANYWHERE, BLOCKED_ENGLISH, is_blocked, parse

SKILL_ID = "translator"
SKILL_VERSION = "0.1.0"
ENGLISH = "en"

CONFIG_KEY = "config.v1"
MEMBER_PREFIX = "member.v1:"    # {"language"}
MESSAGE_PREFIX = "message.v1:"  # {"author", "source", "original", "at"}, until the original expires
AUTHOR_PREFIX = "author.v1:"    # {"author", "source"}, as long as the message exists

CLEANUP_JOB = "cleanup"
CLEANUP_HANDLER = "translator.cleanup.v1"
DAY = 86_400

DEFAULT_CONFIG = {
    "revision": 1, "channelId": None, "maxCharacters": 500, "cooldownSeconds": 10, "retentionDays": 30,
    "blockedWords": "",
}
LIMITS = {"maxCharacters": (50, 1000), "cooldownSeconds": (0, 3600), "retentionDays": (1, 90)}
# A link text can hide another address, and the message would come from the bot.
MASKED_LINK = re.compile(r"\]\(\s*<?\s*[a-z][a-z0-9+.-]*:", re.IGNORECASE)

_ADMIN = ("status", "get-config", "update-config")
_MEMBER = ("check", "approve", "record", "read", "member", "set-language", "delete-request")
_HOST = ("languages", "forget-messages", "forget-member")
APIS = {name: f"translator.{name}.v1" for name in (*_ADMIN, *_MEMBER, *_HOST)}

MANAGEMENT_UI = ManagementUiSchema(
    version="1",
    read_contract=APIS["get-config"],
    write_contract=APIS["update-config"],
    document=ManagementDocumentBinding(read_path="config", write_path="config", revision_path="config.revision",
                                       expected_revision_key="expectedRevision"),
    sections=(
        ManagementSection(id="channel", title="Channel", fields=(
            ManagementField(key="channelId", label="Translator channel", type="discord_channel",
                            config_path="channelId", description="The one channel where /say works."),
        )),
        ManagementSection(id="limits", title="Limits", fields=(
            ManagementField(key="maxCharacters", label="Characters per message", type="integer",
                            config_path="maxCharacters", minimum=50, maximum=1000),
            ManagementField(key="cooldownSeconds", label="Seconds between two messages of one member", type="integer",
                            config_path="cooldownSeconds", minimum=0, maximum=3600),
        )),
        ManagementSection(id="safety", title="Safety and privacy", fields=(
            ManagementField(key="blockedWords", label="Blocked words", type="long_text", config_path="blockedWords",
                            description="One per line, in any language. word* also blocks longer words."),
            ManagementField(key="retentionDays", label="Days until original texts are deleted", type="integer",
                            config_path="retentionDays", minimum=1, maximum=90),
        )),
    ),
)


def _id(value, name):
    """Discord IDs travel as strings, because JSON numbers lose digits in browsers."""
    text = str(value) if type(value) is int else value
    if not isinstance(text, str) or not text.isascii() or not text.isdecimal() or not 0 < int(text) < 2**64:
        raise ValueError(f"{name} must be a Discord ID")
    return str(int(text))


def _text(payload, name):
    value = payload.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} is required")
    return value


def _language(value):
    if value not in CODES:
        raise ValueError("unknown language")
    return value


def validate_config(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping) or set(value) - set(DEFAULT_CONFIG):
        raise ValueError("invalid configuration")
    config = {**deepcopy(DEFAULT_CONFIG), **value}
    if type(config["revision"]) is not int or config["revision"] < 1:
        raise ValueError("invalid revision")
    if config["channelId"] in (None, ""):
        config["channelId"] = None
    else:
        config["channelId"] = _id(config["channelId"], "channelId")
    for name, (low, high) in LIMITS.items():
        if type(config[name]) is not int or not low <= config[name] <= high:
            raise ValueError(f"{name} must be between {low} and {high}")
    if not isinstance(config["blockedWords"], str) or len(config["blockedWords"]) > 4000:
        raise ValueError("blockedWords must be a text of at most 4000 characters")
    parse(config["blockedWords"])
    return config


class TranslatorSkill:
    manifest = SkillManifest(
        id=SKILL_ID,
        name="Translator",
        version=SKILL_VERSION,
        runtime_api_version="1",
        description="One channel where everybody writes and reads in their own language.",
        author="GamerHQ",
        permissions=(SkillCapability.STORAGE_SKILL.value, SkillCapability.STORAGE_ATOMIC.value,
                     SkillCapability.SCHEDULER_JOBS.value, SkillCapability.AUDIT_WRITE.value),
        management_apis=SkillManagementApis(exposes=tuple(ManagementApiContract(i) for i in APIS.values())),
        management_ui=MANAGEMENT_UI,
    )

    def __init__(self, clock=time.time):
        self._clock = clock
        # Last message per member. Only for the pause between messages, so it may be lost on restart.
        self._last: OrderedDict[tuple[int, int], float] = OrderedDict()

    # -- lifecycle
    async def register(self, ctx) -> None:
        for name, contract in APIS.items():
            ctx.management.expose(contract, getattr(self, name.replace("-", "_")))
        ctx.scheduler.register_handler(CLEANUP_HANDLER, self.cleanup)

    async def enable(self, ctx) -> None:
        if await ctx.storage.get(CONFIG_KEY) is None:
            await ctx.storage.compare_and_set(CONFIG_KEY, None, deepcopy(DEFAULT_CONFIG))

    async def start(self, ctx) -> None:
        if await ctx.scheduler.get_job(key=CLEANUP_JOB) is None:
            await ctx.scheduler.upsert_job(
                key=CLEANUP_JOB, handler_id=CLEANUP_HANDLER, payload={},
                schedule={"type": "daily", "hour": 4, "minute": 20, "timezone": "UTC"})

    async def disable(self, ctx) -> None:
        return None

    async def stop(self, ctx) -> None:
        return None

    async def health_check(self, ctx) -> SkillHealth:
        try:
            config = await self._config(ctx)
        except Exception:
            return SkillHealth("FAIL", "Translator configuration is invalid.")
        if config["channelId"] is None:
            return SkillHealth("WARN", "No translator channel is chosen.")
        return SkillHealth("PASS", "Translator configuration is valid.")

    # -- administration
    async def _config(self, ctx):
        stored = await ctx.storage.get(CONFIG_KEY)
        return validate_config(stored if stored is not None else DEFAULT_CONFIG)

    async def status(self, ctx, payload):
        config = await self._config(ctx)
        return {"version": SKILL_VERSION, "channelId": config["channelId"],
                "retentionDays": config["retentionDays"], "blockedWordCount": len(parse(config["blockedWords"]))}

    async def get_config(self, ctx, payload):
        return {"config": await self._config(ctx)}

    async def update_config(self, ctx, payload):
        stored = await ctx.storage.get(CONFIG_KEY)
        current = validate_config(stored if stored is not None else DEFAULT_CONFIG)
        if payload.get("expectedRevision") is not None and payload["expectedRevision"] != current["revision"]:
            raise ManagementConflictError("Translator configuration changed.")
        if not isinstance(payload.get("config"), Mapping):
            raise ValueError("config is required")
        config = validate_config({**current, **payload["config"], "revision": current["revision"] + 1})
        if not await ctx.storage.compare_and_set(CONFIG_KEY, stored, config):
            raise ManagementConflictError("Translator configuration changed.")
        await ctx.audit.write(action="translator.config.updated", target="translator")
        return {"config": config}

    # -- language settings
    async def languages(self, ctx, payload):
        return {"languages": [{"code": code, "name": name, "ownName": own} for code, name, own in LANGUAGES],
                "frequent": FREQUENT}

    @staticmethod
    def _actor(ctx):
        if type(ctx.actor_id) is not int or ctx.actor_id <= 0:
            raise PermissionError("a member is required")
        return ctx.actor_id

    async def _chosen(self, ctx):
        stored = await ctx.storage.get(MEMBER_PREFIX + str(self._actor(ctx)))
        code = stored.get("language") if isinstance(stored, Mapping) else None
        return code if code in CODES else None

    async def member(self, ctx, payload):
        return {"language": await self._chosen(ctx)}

    async def set_language(self, ctx, payload):
        key, code = MEMBER_PREFIX + str(self._actor(ctx)), payload.get("language")
        if code is None:
            await ctx.storage.delete(key)
        else:
            await ctx.storage.set(key, {"language": _language(code)})
        return {"language": code}

    # -- writing
    async def check(self, ctx, payload):
        """Before translating: is this text allowed here and now?"""
        config, actor = await self._config(ctx), self._actor(ctx)
        if config["channelId"] is None:
            return {"ok": False, "reason": "no_channel"}
        if _id(payload.get("channelId"), "channelId") != config["channelId"]:
            return {"ok": False, "reason": "wrong_channel", "channelId": config["channelId"]}
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            return {"ok": False, "reason": "empty"}
        if len(text) > config["maxCharacters"]:
            return {"ok": False, "reason": "too_long", "limit": config["maxCharacters"]}
        wait = self._wait(ctx.guild_id, actor, config)
        if wait:
            return {"ok": False, "reason": "cooldown", "retryAfter": wait}
        if MASKED_LINK.search(text):
            return {"ok": False, "reason": "masked_link"}
        if is_blocked(text, (*BLOCKED_ANYWHERE, *parse(config["blockedWords"]))):
            return {"ok": False, "reason": "blocked"}
        return {"ok": True, "language": await self._chosen(ctx)}

    async def approve(self, ctx, payload):
        """After translating, right before posting: check the English text and start the pause."""
        config, actor = await self._config(ctx), self._actor(ctx)
        english = _text(payload, "english")
        if MASKED_LINK.search(english):
            return {"ok": False, "reason": "masked_link"}
        if is_blocked(english, (*BLOCKED_ENGLISH, *BLOCKED_ANYWHERE, *parse(config["blockedWords"]))):
            return {"ok": False, "reason": "blocked"}
        # Two commands sent at the same moment both pass check(); only one passes here.
        wait = self._wait(ctx.guild_id, actor, config)
        if wait:
            return {"ok": False, "reason": "cooldown", "retryAfter": wait}
        self._last[ctx.guild_id, actor] = self._clock()
        self._last.move_to_end((ctx.guild_id, actor))
        while len(self._last) > 5000:
            self._last.popitem(last=False)
        return {"ok": True}

    def _wait(self, guild_id, actor, config):
        last = self._last.get((guild_id, actor))
        if last is None:
            return 0
        return max(0, int(last + config["cooldownSeconds"] - self._clock() + 0.999))

    async def record(self, ctx, payload):
        """After posting: remember the author and the original of this message."""
        message = _id(payload.get("messageId"), "messageId")
        original = _text(payload, "original")
        if len(original) > LIMITS["maxCharacters"][1]:
            raise ValueError("original is too long")
        saved = await ctx.storage.compare_and_set(MESSAGE_PREFIX + message, None, {
            "author": str(self._actor(ctx)), "source": _language(payload.get("source")), "original": original,
            "at": int(self._clock())})
        return {"saved": saved}

    # -- reading
    async def _message(self, ctx, payload):
        message = _id(payload.get("messageId"), "messageId")
        for prefix in (MESSAGE_PREFIX, AUTHOR_PREFIX):
            stored = await ctx.storage.get(prefix + message)
            if isinstance(stored, Mapping):
                return stored
        return {}

    async def read(self, ctx, payload):
        """What a click on Translate shows this member. The Host has the English text."""
        language = await self._chosen(ctx)
        if language is None:
            return {"action": "choose_language"}
        if language == ENGLISH:
            return {"action": "english", "language": language}
        message = await self._message(ctx, payload)
        if message.get("source") == language and message.get("original"):
            return {"action": "original", "language": language, "text": message["original"]}
        return {"action": "translate", "language": language}

    # -- deleting
    async def delete_request(self, ctx, payload):
        """The author may delete; the Host says whether the member is a moderator."""
        actor = str(self._actor(ctx))
        author = (await self._message(ctx, payload)).get("author")
        moderator = payload.get("moderator") is True
        allowed = moderator or author == actor
        return {"allowed": allowed, "author": author if allowed else None}

    async def forget_messages(self, ctx, payload):
        """Called for every deleted message, whoever deleted it."""
        messages = payload.get("messageIds")
        if not isinstance(messages, (list, tuple)) or not 1 <= len(messages) <= 100:
            raise ValueError("messageIds must contain 1 to 100 IDs")
        for message in {_id(m, "messageId") for m in messages}:
            await ctx.storage.delete(MESSAGE_PREFIX + message)
            await ctx.storage.delete(AUTHOR_PREFIX + message)
        return {"forgotten": True}

    async def forget_member(self, ctx, payload):
        """A member left the server: their language setting goes."""
        await ctx.storage.delete(MEMBER_PREFIX + _id(payload.get("memberId"), "memberId"))
        return {"forgotten": True}

    async def cleanup(self, ctx, payload) -> None:
        """Daily: remove originals after the retention time, keep only who wrote the message."""
        limit = self._clock() - (await self._config(ctx))["retentionDays"] * DAY
        after = ""
        while keys := await ctx.storage.list_keys(prefix=MESSAGE_PREFIX, after=after, limit=200):
            for key in keys:
                stored = await ctx.storage.get(key)
                if not isinstance(stored, Mapping) or stored.get("at", 0) >= limit:
                    continue
                await ctx.storage.transact(checks={key: stored}, writes={
                    key: None, AUTHOR_PREFIX + key.removeprefix(MESSAGE_PREFIX):
                        {"author": stored.get("author"), "source": stored.get("source")}})
            after = keys[-1]


def create_skill():
    return TranslatorSkill()
