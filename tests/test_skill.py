import asyncio
import json
import tomllib
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from skill_runtime.contracts.management import ManagementConflictError
from skill_runtime.contracts.schedule import schedule_from_dict

from gamerhq_skill_translator import create_skill
from gamerhq_skill_translator.languages import CODES, FREQUENT, LANGUAGES
from gamerhq_skill_translator.skill import APIS, AUTHOR_PREFIX, CLEANUP_HANDLER, DAY, MESSAGE_PREFIX, TranslatorSkill

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = "900000000000000001"
ANNA, BEN = 11, 22


class Storage:
    def __init__(self):
        self.data = {}

    async def get(self, key):
        return deepcopy(self.data.get(key))

    async def set(self, key, value):
        self.data[key] = json.loads(json.dumps(value))

    async def delete(self, key):
        self.data.pop(key, None)

    async def transact(self, *, checks, writes):
        if any(self.data.get(k) != v for k, v in checks.items()):
            return False
        for key, value in writes.items():
            self.data.pop(key, None) if value is None else self.data.__setitem__(key, deepcopy(value))
        return True

    async def compare_and_set(self, key, expected, value):
        return await self.transact(checks={key: expected}, writes={key: value})

    async def list_keys(self, *, prefix, after="", limit=100):
        return tuple(sorted(k for k in self.data if k.startswith(prefix) and k > after)[:limit])


class Scheduler:
    def __init__(self):
        self.jobs, self.handlers = {}, {}

    async def get_job(self, *, key):
        return self.jobs.get(key)

    async def upsert_job(self, *, key, handler_id, schedule, payload):
        schedule_from_dict(schedule)
        self.jobs[key] = handler_id

    def register_handler(self, handler_id, handler):
        self.handlers[handler_id] = handler


class World:
    def __init__(self):
        self.now = 1_800_000_000.0
        self.skill = TranslatorSkill(clock=lambda: self.now)
        self.storage, self.scheduler, self.audit, self.handlers = Storage(), Scheduler(), [], {}

        async def write(**entry):
            self.audit.append(entry)
        self.audit_port = SimpleNamespace(write=write)
        run(self.skill.register(SimpleNamespace(
            management=SimpleNamespace(expose=self.handlers.__setitem__), scheduler=self.scheduler)))
        run(self.skill.enable(self.ctx()))
        run(self.skill.start(self.ctx()))

    def ctx(self, actor=None, guild=1):
        return SimpleNamespace(guild_id=guild, actor_id=actor, storage=self.storage, scheduler=self.scheduler,
                               audit=self.audit_port)

    def call(self, name, actor=None, guild=1, **payload):
        return dict(run(self.handlers[APIS[name]](self.ctx(actor, guild), payload)))

    def post(self, actor=ANNA, message="1", source="de", original="Hallo zusammen"):
        return self.call("record", actor, messageId=message, original=original, source=source)


def run(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture
def world():
    world = World()
    world.call("update-config", ANNA, config={"channelId": CHANNEL}, expectedRevision=1)
    return world


def test_manifest_matches_the_package_metadata():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    manifest = create_skill().manifest
    assert manifest.id == project["tool"]["gamerhq"]["skill-id"] == "translator"
    assert manifest.version == project["project"]["version"]
    assert list(manifest.permissions) == project["tool"]["gamerhq"]["capabilities"]
    assert {c.id for c in manifest.management_apis.exposes} == set(World().handlers)


def test_no_host_or_discord_imports():
    for path in (ROOT / "gamerhq_skill_translator").glob("*.py"):
        for name in ("discord", "database", "services", "cogs", "hosts", "config", "logging"):
            assert f"import {name}" not in path.read_text() and f"from {name}" not in path.read_text()


def test_every_language_of_the_service_can_be_chosen():
    lock = json.loads((ROOT / "service" / "models.lock.json").read_text())["directions"]
    assert CODES == {p[:-3] for p in lock if p.endswith("-en") and p != "no-en"} | {"en"}
    assert len(LANGUAGES) == len(CODES) and FREQUENT <= 24


def test_off_until_a_channel_is_chosen():
    fresh = World()
    assert fresh.call("check", ANNA, channelId=CHANNEL, text="Hallo") == {"ok": False, "reason": "no_channel"}
    assert run(fresh.skill.health_check(fresh.ctx())).state == "WARN"


def test_check_allows_and_returns_the_chosen_language(world):
    assert world.call("check", ANNA, channelId=CHANNEL, text="Hallo") == {"ok": True, "language": None}
    world.call("set-language", ANNA, language="de")
    assert world.call("check", ANNA, channelId=CHANNEL, text="Hallo") == {"ok": True, "language": "de"}


@pytest.mark.parametrize("text, reason", [
    (" ", "empty"), (None, "empty"), ("x" * 501, "too_long"), ("du Kanake", "blocked"),
    ("[free nitro](https://evil.example)", "masked_link"), ("[x]( <HTTPS://evil.example>)", "masked_link")])
def test_check_refuses(world, text, reason):
    answer = world.call("check", ANNA, channelId=CHANNEL, text=text)
    assert (answer["ok"], answer["reason"]) == (False, reason)


def test_check_refuses_other_channels(world):
    assert world.call("check", ANNA, channelId="5", text="Hallo") == {
        "ok": False, "reason": "wrong_channel", "channelId": CHANNEL}


def test_the_translation_is_filtered_too(world):
    assert world.call("approve", ANNA, english="kill yourself") == {"ok": False, "reason": "blocked"}
    assert world.call("approve", ANNA, english="[a](http://b.example)")["reason"] == "masked_link"
    # A refused text costs no pause.
    assert world.call("approve", ANNA, english="Hello") == {"ok": True}


def test_pause_between_messages_is_per_member_and_server(world):
    assert world.call("approve", ANNA, english="Hello")["ok"]
    world.now += 3
    assert world.call("approve", ANNA, english="Hello") == {"ok": False, "reason": "cooldown", "retryAfter": 7}
    assert world.call("check", ANNA, channelId=CHANNEL, text="Hallo")["reason"] == "cooldown"
    assert world.call("approve", BEN, english="Hello")["ok"]
    assert world.call("approve", ANNA, guild=2, english="Hello")["ok"]
    world.now += 7
    assert world.call("approve", ANNA, english="Hello")["ok"]


def test_reading(world):
    world.post()
    assert world.call("read", BEN, messageId="1") == {"action": "choose_language"}
    world.call("set-language", BEN, language="vi")
    assert world.call("read", BEN, messageId="1") == {"action": "translate", "language": "vi"}
    world.call("set-language", BEN, language="de")
    assert world.call("read", BEN, messageId="1") == {"action": "original", "language": "de", "text": "Hallo zusammen"}
    world.call("set-language", BEN, language="en")
    assert world.call("read", BEN, messageId="1") == {"action": "english", "language": "en"}


def test_language_can_be_removed_and_must_exist(world):
    world.call("set-language", ANNA, language="de")
    assert world.call("member", ANNA) == {"language": "de"}
    with pytest.raises(ValueError):
        world.call("set-language", ANNA, language="xx")
    world.call("set-language", ANNA, language=None)
    assert world.call("member", ANNA) == {"language": None}


def test_only_the_author_and_moderators_may_delete(world):
    world.post(ANNA)
    assert world.call("delete-request", ANNA, messageId="1") == {"allowed": True, "author": "11"}
    assert world.call("delete-request", BEN, messageId="1") == {"allowed": False, "author": None}
    assert world.call("delete-request", BEN, messageId="1", moderator="yes")["allowed"] is False
    assert world.call("delete-request", BEN, messageId="1", moderator=True) == {"allowed": True, "author": "11"}
    assert world.call("delete-request", ANNA, messageId="404")["allowed"] is False


def test_a_deleted_message_leaves_nothing_behind(world):
    world.post()
    world.call("forget-messages", messageIds=["1", "2"])
    assert not [k for k in world.storage.data if "1" in k.split(":")[1:]]


def test_a_member_who_left_is_forgotten(world):
    world.call("set-language", ANNA, language="de")
    world.call("forget-member", memberId=str(ANNA))
    assert world.call("member", ANNA) == {"language": None}


def test_a_message_is_recorded_once(world):
    assert world.post()["saved"] is True
    assert world.post(BEN, original="anders")["saved"] is False
    assert world.storage.data[MESSAGE_PREFIX + "1"]["author"] == str(ANNA)


def test_originals_expire_but_the_author_can_still_delete(world):
    world.call("set-language", BEN, language="de")
    for number in range(250):
        world.post(message=str(1000 + number))
    world.now += 29 * DAY
    world.post(message="5000")
    world.now += 2 * DAY
    run(world.scheduler.handlers[CLEANUP_HANDLER](world.ctx(), {}))
    assert [k for k in world.storage.data if k.startswith(MESSAGE_PREFIX)] == [MESSAGE_PREFIX + "5000"]
    assert world.storage.data[AUTHOR_PREFIX + "1000"] == {"author": "11", "source": "de"}
    assert world.call("read", BEN, messageId="1000") == {"action": "translate", "language": "de"}
    assert world.call("delete-request", ANNA, messageId="1000")["allowed"]


def test_configuration(world):
    config = world.call("get-config", ANNA)["config"]
    assert config["revision"] == 2 and config["channelId"] == CHANNEL
    with pytest.raises(ManagementConflictError):
        world.call("update-config", ANNA, config={"maxCharacters": 300}, expectedRevision=1)
    for wrong in ({"maxCharacters": 5000}, {"maxCharacters": True}, {"channelId": "abc"}, {"extra": 1},
                  {"blockedWords": 5}, {"retentionDays": 0}):
        with pytest.raises(ValueError):
            world.call("update-config", ANNA, config=wrong)
    assert world.call("get-config", ANNA)["config"] == config


def test_own_words_are_used_at_once(world):
    world.call("update-config", ANNA, config={"blockedWords": "blödmann*"})
    assert world.call("check", ANNA, channelId=CHANNEL, text="ihr Blumen")["ok"]
    assert world.call("check", ANNA, channelId=CHANNEL, text="ihr Blödmänner")["reason"] == "blocked"


def test_audit_never_contains_texts_or_words(world):
    world.call("update-config", ANNA, config={"blockedWords": "geheim"})
    world.post(original="mein Text")
    assert "geheim" not in str(world.audit) and "mein Text" not in str(world.audit)


@pytest.mark.parametrize("name", ["check", "approve", "record", "read", "member", "set-language", "delete-request"])
def test_member_calls_need_a_member(world, name):
    with pytest.raises((PermissionError, ValueError)):
        world.call(name, None, channelId=CHANNEL, text="x", english="x", original="x", source="de", messageId="1")


def test_the_cleanup_job_is_created_once(world):
    world.scheduler.jobs["cleanup"] = "kept"
    run(world.skill.start(world.ctx()))
    assert world.scheduler.jobs == {"cleanup": "kept"}
