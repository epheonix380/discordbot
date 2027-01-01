"""Check that the bot actually starts, without connecting to Discord.

Runs the real main.py (every import, django.setup(), command registration, the
scheduler) with two things replaced: discord.Client.start, and the OpenDota
request made at import time. Then checks that:

  - the slash commands are registered,
  - the database answers through helpers.db and has its tables, and
  - a `,help` DM is routed to a handler that replies.

Needs a migrated database, but no Discord token:

    python manage.py migrate
    python scripts/smoke_test.py
"""
import asyncio
import os
import runpy
import sys
import tempfile
import traceback
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Set before main.py calls load_dotenv(), which never overrides existing values,
# so a real token in .env is not used.
os.environ["TOKEN"] = "smoke-test"
_tmp = tempfile.mkdtemp(prefix="discordbot-smoke-")
os.environ["LOG_DIR"] = _tmp
os.environ["HEARTBEAT_FILE"] = os.path.join(_tmp, "heartbeat")

import discord
import requests
from discord import app_commands

EXPECTED_COMMANDS = {"test", "hero", "ping", "guess"}

trees = []
passed = False

_tree_init = app_commands.CommandTree.__init__


def record_tree(self: app_commands.CommandTree, *args: object, **kwargs: object) -> None:
    _tree_init(self, *args, **kwargs)
    trees.append(self)


async def check(client: discord.Client) -> None:
    names = {command.name for command in trees[0].get_commands()}
    missing = EXPECTED_COMMANDS - names
    assert not missing, f"slash commands not registered: {missing}"

    # Imported here because models need the django.setup() main.py does.
    from helpers.db import sync_to_async
    from storage.models import Guild, SpotifyLink

    await sync_to_async(Guild.objects.count)()
    await sync_to_async(SpotifyLink.objects.count)()

    message = MagicMock(guild=None, content=",help")
    message.channel.send = AsyncMock()
    message.delete = AsyncMock()
    await client.on_message(message)
    message.channel.send.assert_awaited_once()


async def fake_start(self: discord.Client, *args: object, **kwargs: object) -> None:
    global passed
    try:
        await check(self)
        passed = True
    except BaseException:  # noqa: BLE001 - anything at all is a failure
        traceback.print_exc(file=sys.__stderr__)
    finally:
        # main.py ends in loop.run_forever(); this lets it return.
        asyncio.get_running_loop().stop()


app_commands.CommandTree.__init__ = record_tree
discord.Client.start = fake_start
# An OpenDota outage should not fail CI.
requests.get = MagicMock(
    return_value=MagicMock(json=lambda: [{"localized_name": "Axe"}])
)

runpy.run_path(str(ROOT / "main.py"), run_name="__main__")

sys.__stdout__.write("Smoke test passed\n" if passed else "Smoke test FAILED\n")
sys.exit(0 if passed else 1)
