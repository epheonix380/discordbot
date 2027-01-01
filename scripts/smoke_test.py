"""Check that the bot actually starts, without connecting to Discord.

Runs the real main.py (every import, django.setup(), command registration, the
scheduler) with discord.Client.start replaced and HTTP requests
failing, as starting must not depend on another service. Then checks that:

  - the slash commands are registered,
  - the database answers through helpers.db and has its tables, and
  - a `,help` DM is routed to a handler that replies.

Needs a migrated database, but no Discord token:

    python manage.py migrate
    python scripts/smoke_test.py
"""
import os
import runpy
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any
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

trees: list[app_commands.CommandTree] = []
passed = False

_tree_init = app_commands.CommandTree.__init__


def record_tree(self: app_commands.CommandTree, *args: Any, **kwargs: Any) -> None:  # noqa: ANN401
    _tree_init(self, *args, **kwargs)
    trees.append(self)


async def check(client: Any) -> None:  # noqa: ANN401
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
    # Returning ends main.py, as if the bot had shut down.


setattr(app_commands.CommandTree, "__init__", record_tree)  # noqa: B010
setattr(discord.Client, "start", fake_start)  # noqa: B010
requests.get = MagicMock(side_effect=requests.ConnectionError("offline"))

runpy.run_path(str(ROOT / "main.py"), run_name="__main__")

# main.py redirects stdout into its log, so write to the real one.
os.write(1, b"Smoke test passed\n" if passed else b"Smoke test FAILED\n")
sys.exit(0 if passed else 1)
