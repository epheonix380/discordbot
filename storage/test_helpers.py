import datetime
import logging
import os
import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase, TransactionTestCase

from helpers import (
    choiceStore,
    gamesStore,
    gthStore,
    guildStore,
    observability,
    spotifyStore,
    statsStore,
    timeStrore,
)
from helpers.db import sync_db, sync_to_async
from helpers.timeUtils import getTimeFromString
from storage.models import (
    Guild,
    GuildActivity,
    Member,
    MemberGuildActivity,
    WeightedGuildActivity,
)


class DbWrapperTestCase(SimpleTestCase):
    def test_every_form_calls_through_and_guards_the_connection(self) -> None:
        def double(value: int, plus: int = 0) -> int:
            return value * 2 + plus

        with patch("helpers.db.close_old_connections") as close:
            self.assertEqual(sync_db(double)(2, plus=1), 5)
            self.assertEqual(async_to_sync(sync_to_async(double))(2, plus=1), 5)
            self.assertEqual(async_to_sync(sync_to_async(thread_sensitive=True)(double))(2), 4)
            self.assertEqual(close.call_count, 6)

    def test_connection_is_closed_after_an_error(self) -> None:
        with patch("helpers.db.close_old_connections") as close:
            with self.assertRaises(ZeroDivisionError):
                sync_db(lambda: 1 // 0)()
            self.assertEqual(close.call_count, 2)


class ChoiceStoreTestCase(TransactionTestCase):
    def test_recent_choice(self) -> None:
        get, save = async_to_sync(choiceStore.getRecentChoice), async_to_sync(choiceStore.setRecentChoice)
        self.assertIsNone(get(uid=1))
        save(uid=1, list=["a", "b"], name="lunch")
        save(uid=1, list=["c"])
        self.assertEqual(get(uid=1), ["c"])
        self.assertEqual(get(uid=1, name="lunch"), ["a", "b"])
        self.assertIsNone(get(uid=2))


class GamesStoreTestCase(TransactionTestCase):
    def test_subscriptions(self) -> None:
        create = async_to_sync(gamesStore.getOrCreate)
        game, created = create(appid="570", channelid=3, guildid=2)
        self.assertTrue(created)
        self.assertEqual(game["appid"], "570")
        self.assertFalse(create(appid="570", channelid=4, guildid=2)[1])

        async_to_sync(gamesStore.updateCurrentVersion)("570", "9", patchVersion="p", name="Dota 2")
        async_to_sync(gamesStore.updateCurrentVersion)("570", "10")
        (game,) = async_to_sync(gamesStore.getAllGames)()
        self.assertEqual((game["name"], game["version"], game["patchVersion"]), ("Dota 2", "10", "p"))

        channels = async_to_sync(gamesStore.getAllChannelsForGame)("570")
        self.assertEqual([c["channel"] for c in channels], [
            {"channel_id": "3", "guild": "2"}, {"channel_id": "4", "guild": "2"},
        ])
        self.assertEqual(len(async_to_sync(gamesStore.getAllGamesForChannel)(3)), 1)


class GuildStoreTestCase(TransactionTestCase):
    def test_channels(self) -> None:
        for get, save in (
            (guildStore.getNSFWChannel, guildStore.setNSFWChannel),
            (guildStore.getGuessTheHeroChannel, guildStore.setGuessTheHeroChannel),
        ):
            self.assertIsNone(async_to_sync(get)(2))
            async_to_sync(save)(2, "<#444>")
            self.assertEqual(async_to_sync(get)(2), "<#444>")


class GuessTheHeroStoreTestCase(TransactionTestCase):
    def call(self, name: str, *args: object) -> object:
        return async_to_sync(getattr(gthStore, name))(*args)

    def test_no_game(self) -> None:
        for name, expected in (
            ("getHeroGuessCount", False), ("getHeroClueCount", False), ("getHeroGuessed", False),
            ("getHeroName", None), ("getHeroImage", None), ("getHeroReady", None), ("setHeroGuessed", None),
        ):
            self.assertEqual(self.call(name, 2), expected, name)
        for name, expected in (
            ("getHeroGuessCountViaMsgId", False), ("getHeroGuessedViaMsgId", False),
            ("getHeroNameViaMsgId", None), ("setHeroGuessedViaMsgId", None),
        ):
            self.assertEqual(self.call(name, 2, 7), expected, name)
        self.assertIs(self.call("setHeroNameViaUserId", 1, "Axe"), False)

    def test_latest_game(self) -> None:
        self.call("setHeroImage", 2, "old.png", 6, 1)
        pk = self.call("setHeroImage", 2, "new.png", 7, 1)
        self.assertIsInstance(pk, str)
        self.assertIs(self.call("getHeroReady", 2), True)
        self.assertIs(self.call("setHeroNameViaUserId", 1, "Axe"), True)
        self.assertIs(self.call("getHeroReady", 2), False)
        self.assertEqual(self.call("getHeroName", 2), "Axe")
        self.assertEqual(self.call("getHeroImage", 2), "new.png")
        self.call("addGuessCount", 2)
        self.call("addGuessCountViaMsgId", 2, 7)
        self.call("addClueCount", 2)
        self.assertEqual(self.call("getHeroGuessCount", 2), 2)
        self.assertEqual(self.call("getHeroClueCount", 2), 1)
        self.call("setHeroGuessed", 2)
        self.assertIs(self.call("getHeroGuessed", 2), True)

    def test_game_by_message(self) -> None:
        pk = self.call("setHeroImage", 2, "a.png", 6, 1)
        self.call("setHeroImage", 2, "b.png", 7, 1)
        self.call("setHeroName", pk, "Lina")
        self.assertEqual(self.call("getHeroNameViaMsgId", 2, 6), "Lina")
        self.call("setHeroGuessedViaMsgId", 2, 6)
        self.assertIs(self.call("getHeroGuessedViaMsgId", 2, 6), True)
        self.assertIs(self.call("getHeroGuessedViaMsgId", 2, 7), False)
        self.assertEqual(self.call("getHeroGuessCountViaMsgId", 2, 6), 0)
        self.call("setMsgId", pk, 8)
        self.assertEqual(self.call("getHeroNameViaMsgId", 2, 8), "Lina")


class SpotifyStoreTestCase(TransactionTestCase):
    def test_link(self) -> None:
        get = async_to_sync(spotifyStore.getLink)
        self.assertIsNone(get(1))
        self.assertIsNone(spotifyStore.getLinkSync(1))
        self.assertFalse(spotifyStore.setCredentialsSync(1, "x"))
        self.assertTrue(async_to_sync(spotifyStore.setLink)(1, "one", "nyan", "streaming"))
        self.assertFalse(async_to_sync(spotifyStore.setLink)(1, "two", "nyan", "streaming"))
        self.assertTrue(spotifyStore.setCredentialsSync(1, "three"))
        expected = {"credentials": "three", "spotify_username": "nyan", "scope": "streaming"}
        self.assertEqual(get(1), expected)
        self.assertEqual(spotifyStore.getLinkSync(1), expected)
        self.assertTrue(async_to_sync(spotifyStore.deleteLink)(1))
        self.assertFalse(async_to_sync(spotifyStore.deleteLink)(1))


class TimeStoreTestCase(TransactionTestCase):
    def test_format_and_default_timezone(self) -> None:
        self.assertEqual(async_to_sync(timeStrore.getFormat)(1), "%H:%M on %d-%m-%Y")
        self.assertIsNone(async_to_sync(timeStrore.getDefaultTimezone)(1))
        async_to_sync(timeStrore.setFormat)(1, "%H")
        self.assertEqual(async_to_sync(timeStrore.getFormat)(1), "%H")
        self.assertIsNone(async_to_sync(timeStrore.getDefaultTimezone)(1))
        async_to_sync(timeStrore.setDefaultTimezone)(1, "Asia/Bangkok")
        self.assertEqual(async_to_sync(timeStrore.getDefaultTimezone)(1), "Asia/Bangkok")

    def test_saved_timezones(self) -> None:
        async_to_sync(timeStrore.addTimezone)(1, "Asia/Bangkok")
        zones = async_to_sync(timeStrore.getTimezones)(1)
        self.assertEqual([zone["time_zone"] for zone in zones], ["Asia/Bangkok"])
        self.assertTrue(async_to_sync(timeStrore.removeTimezone)(1, "Asia/Bangkok"))
        self.assertFalse(async_to_sync(timeStrore.removeTimezone)(1, "Asia/Bangkok"))

    def test_time_from_string(self) -> None:
        self.assertEqual(getTimeFromString("09:05"), datetime.time(9, 5))
        self.assertEqual(getTimeFromString("1:30pm"), datetime.time(13, 30))


class StatsStoreTestCase(TransactionTestCase):
    def setUp(self) -> None:
        # The reports are written to the working directory.
        self.addCleanup(os.chdir, os.getcwd())
        directory = self.enterContext(tempfile.TemporaryDirectory())
        os.chdir(directory)

    def post(self, message_id: int, nsfw: int = 0) -> object:
        message = MagicMock(id=message_id, content="three short words", attachments=[1, 2])
        message.author.id, message.channel.id = 1, 3
        return async_to_sync(statsStore.addGuildActivity)(2, message, nsfw)

    def test_unknown_guild_is_ignored(self) -> None:
        self.assertIsNone(self.post(10))
        self.assertFalse(GuildActivity.objects.exists())

    def test_messages_are_counted(self) -> None:
        Guild.objects.create(guild_id="2")
        self.assertIs(self.post(10), True)
        self.assertIs(self.post(11, nsfw=1), False)
        for row in (GuildActivity.objects.get(), MemberGuildActivity.objects.get()):
            self.assertEqual((row.activity, row.word_count, row.image_count, row.nsfw_count), (2, 6, 4, 1))
        event = WeightedGuildActivity.objects.get()
        self.assertEqual((event.activity, event.startingMessage, event.endingMessage), (2, "10", "11"))

    def test_conversation_restarts_after_a_pause(self) -> None:
        Guild.objects.create(guild_id="2")
        self.post(10)
        WeightedGuildActivity.objects.update(
            dateTime=datetime.datetime.now(tz=datetime.timezone.utc) - datetime.timedelta(hours=1)
        )
        self.post(11)
        event = WeightedGuildActivity.objects.get()
        self.assertEqual((event.activity, event.startingMessage), (1, "11"))

    def test_events(self) -> None:
        guild = Guild.objects.create(guild_id="2")
        get = async_to_sync(statsStore.getEvents)
        self.assertIsNone(get(2, 5))
        for activity in (24, 25, 30):
            WeightedGuildActivity.objects.create(
                guild=guild, activity=activity, channel_id="3", startingMessage=str(activity)
            )
        self.assertEqual([e["startingMessage"] for e in get(2, 5) or []], ["30", "25"])
        (latest,) = get(2, 1) or []
        self.assertIsInstance(latest["dateTime"], datetime.datetime)

    def test_reports(self) -> None:
        guild, member = Guild.objects.create(guild_id="2"), Member.objects.create(member_id="1")
        GuildActivity.objects.create(guild=guild, activity=41)
        MemberGuildActivity.objects.create(guild=guild, member=member, activity=42)
        today = datetime.datetime.now(tz=datetime.timezone.utc)
        for name, activity in (
            (async_to_sync(statsStore.getGuildActivity)(2), 41),
            (async_to_sync(statsStore.getIndividualGuildID)(2, 1), 42),
        ):
            with zipfile.ZipFile(name) as report:
                self.assertIn(f"<v>{activity}</v>", report.read("xl/worksheets/sheet1.xml").decode())
                strings = report.read("xl/sharedStrings.xml").decode()
            self.assertIn("Messages Sent", strings)
            self.assertIn(f"{today.day}/{today.month}/{today.year}", strings)


class ObservabilityTestCase(SimpleTestCase):
    def test_cleanup_removes_only_old_media_and_rotated_logs(self) -> None:
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ("old.png", "old.txt", "bot.log", "bot.log.1", "new.png"):
            (directory / name).touch()
            if name != "new.png":
                os.utime(directory / name, (time.time() - 7200,) * 2)
        with patch.multiple(observability, IMAGE_DIR=directory, LOG_DIR=directory):
            self.assertEqual(observability.cleanup_old_files(), (1, 1))
        self.assertEqual({p.name for p in directory.iterdir()}, {"old.txt", "bot.log", "new.png"})

    def test_printed_lines_become_log_records(self) -> None:
        with self.assertLogs("test-stdout", logging.INFO) as logs:
            stream = observability._StreamToLogger(logging.getLogger("test-stdout"), logging.INFO)
            print("one\n\ntwo", file=stream)  # noqa: T201 - print is what is being tested
            stream.write("three")
            stream.flush()
        self.assertEqual([record.getMessage() for record in logs.records], ["one", "two", "three"])
