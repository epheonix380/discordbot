import datetime
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytz
import requests
from asgiref.sync import async_to_sync
from django.test import SimpleTestCase, TransactionTestCase

from commands.admin import admin
from commands.choices import choices, saveChoices
from commands.guessTheHero import auto_complete, guessHero, guessTheHeroHandler, saveHeroName
from commands.summary import handleSummary
from helpers import dota2Heroes
from helpers.reminders import (
    handleReminderAdd,
    handleReminderCheck,
    nextOccurrence,
    parseClock,
)
from storage.models import (
    GuessTheHero,
    Guild,
    Member,
    MemberReminder,
    TimeZone,
    WeightedGuildActivity,
)

UTC = datetime.timezone.utc


def make_message(content: str, author: Optional[MagicMock] = None) -> MagicMock:
    message = MagicMock(content=content, author=author or MagicMock(id=111))
    message.guild.id = 222
    message.channel.id = 333
    message.channel.send = AsyncMock()
    return message


def sent(message: MagicMock) -> str:
    message.channel.send.assert_awaited_once()
    return message.channel.send.call_args.args[0]


def http_error(kind: type, status: int) -> discord.HTTPException:
    return kind(MagicMock(status=status, reason="test"), "test")


class AdminTestCase(TransactionTestCase):
    def member(self, allowed: bool) -> MagicMock:
        member = MagicMock(
            spec=discord.Member, guild_permissions=discord.Permissions(manage_guild=allowed)
        )
        member.guild = MagicMock(id=222)
        return member

    def test_member_without_permission_is_refused(self) -> None:
        message = make_message(",admin nsfw <#444>", self.member(False))
        async_to_sync(admin)(message)
        self.assertIn("Manage Server", sent(message))
        self.assertFalse(Guild.objects.exists())

    def test_webhook_is_refused(self) -> None:
        message = make_message(",admin nsfw <#444>", MagicMock(spec=discord.User))
        async_to_sync(admin)(message)
        self.assertFalse(Guild.objects.exists())

    def test_manager_sets_each_channel(self) -> None:
        for setting in ("nsfw", "guessTheHero"):
            async_to_sync(admin)(make_message(f",admin {setting} <#444>", self.member(True)))
        guild = Guild.objects.get(guild_id="222")
        self.assertEqual((guild.nsfw_channel, guild.guess_the_hero), ("444", "444"))

    def test_bare_command_shows_usage(self) -> None:
        message = make_message(",admin", self.member(True))
        async_to_sync(admin)(message)
        self.assertIn("Use `,admin", sent(message))


class HeroListTestCase(SimpleTestCase):
    def setUp(self) -> None:
        self.enterContext(patch.object(dota2Heroes, "_heroes", []))

    def test_outage_is_survived_and_then_retried(self) -> None:
        interaction = MagicMock()
        interaction.response.send_message = AsyncMock()
        online = MagicMock(json=lambda: [{"localized_name": "Axe", "legs": 2}])
        with patch("requests.get", side_effect=[requests.ConnectionError, requests.Timeout, online]) as get:
            self.assertEqual(async_to_sync(auto_complete)(interaction, "a"), [])
            async_to_sync(saveHeroName)(interaction, "Axe")
            self.assertIn("unavailable", interaction.response.send_message.call_args.args[0])
            choices = async_to_sync(auto_complete)(interaction, "a")
            self.assertEqual([choice.name for choice in choices], ["Axe"])
            self.assertEqual(async_to_sync(dota2Heroes.getHeroField)("Axe", "legs"), 2)
            self.assertEqual(get.call_count, 3)


class ReminderAddTestCase(TransactionTestCase):
    def add(self, content: str) -> str:
        message = make_message(content)
        async_to_sync(handleReminderAdd)(message)
        return sent(message)

    def assertDue(self, **delay: int) -> MemberReminder:
        reminder = MemberReminder.objects.get()
        expected = datetime.datetime.now(tz=UTC) + datetime.timedelta(**delay)
        self.assertLess(abs(reminder.time - expected), datetime.timedelta(seconds=5))
        return reminder

    def test_time_after_the_task(self) -> None:
        reply = self.add(",remind me to call mum in 1 hour 30 min")
        self.assertEqual(reply, "I'll remind you in 1 hour 30 min to call mum")
        reminder = self.assertDue(hours=1, minutes=30)
        self.assertEqual((reminder.reminder_text, reminder.target), ("call mum", None))

    def test_time_before_the_task(self) -> None:
        self.add(",remind <@555> in 2 days to pay rent")
        reminder = self.assertDue(days=2)
        self.assertEqual((reminder.reminder_text, reminder.target), ("pay rent", "555"))

    def test_task_containing_in_and_at(self) -> None:
        self.add(",remind me to look at the cake in the oven in 10 minutes")
        self.assertEqual(self.assertDue(minutes=10).reminder_text, "look at the cake in the oven")

    def test_clock_time_uses_the_default_timezone(self) -> None:
        self.assertIn("No default timezone", self.add(",remind me to eat at 12:30pm"))
        zone = TimeZone.objects.create(time_zone="Asia/Bangkok")
        Member.objects.update_or_create(member_id="111", defaults={"time_zone": zone})
        self.add(",remind me to eat at 12:30pm")
        reminder = MemberReminder.objects.get()
        local = reminder.time.astimezone(pytz.timezone("Asia/Bangkok"))
        self.assertEqual((local.hour, local.minute), (12, 30))
        self.assertGreater(reminder.time, datetime.datetime.now(tz=UTC))

    def test_invalid_requests_save_nothing(self) -> None:
        for content in (
            ",remind", ",remind me", ",remind me to eat", ",remind bob to eat in 5 minutes",
            ",remind me in 5 minutes", ",remind me to eat in 0 minutes",
            ",remind me to eat at 25:00", ",remind me to eat in 99999999999 days",
            ",remind me to eat at 5pm in 5 minutes",
        ):
            with self.subTest(content):
                self.add(content)
                self.assertFalse(MemberReminder.objects.exists())


class ClockTestCase(SimpleTestCase):
    def test_twelve_hour_clock(self) -> None:
        for text, hour in (("12am", 0), ("12pm", 12), ("1pm", 13), ("13:00", 13)):
            self.assertEqual(parseClock(text), datetime.time(hour=hour))
        self.assertIsNone(parseClock("13pm"))

    def test_tomorrow_keeps_the_clock_time_across_dst(self) -> None:
        zone = pytz.timezone("America/New_York")
        now = zone.localize(datetime.datetime(2026, 3, 7, 12, 0))  # noqa: DTZ001 - localize adds it
        time = nextOccurrence(datetime.time(hour=9), zone, now)
        self.assertEqual(time.isoformat(), "2026-03-08T09:00:00-04:00")


class ReminderDeliveryTestCase(TransactionTestCase):
    def setUp(self) -> None:
        self.user = MagicMock(send=AsyncMock())
        self.channel = MagicMock(send=AsyncMock())
        self.client_ = MagicMock(
            fetch_user=AsyncMock(return_value=self.user),
            get_partial_messageable=MagicMock(return_value=self.channel),
        )

    def create(self, age: datetime.timedelta, **fields: Any) -> MemberReminder:  # noqa: ANN401
        member, _ = Member.objects.get_or_create(member_id="111")
        return MemberReminder.objects.create(
            member=member, reminder_text="eat", origin_channel="333",
            time=datetime.datetime.now(tz=UTC) - age, **fields,
        )

    def check(self) -> None:
        async_to_sync(handleReminderCheck)(self.client_)

    def test_due_reminder_is_sent_once(self) -> None:
        self.create(datetime.timedelta(seconds=30))
        self.create(datetime.timedelta(hours=-1))
        self.check()
        self.check()
        self.user.send.assert_awaited_once_with("Reminder to: eat")

    def test_reminder_for_someone_else_cannot_ping_everyone(self) -> None:
        self.create(datetime.timedelta(seconds=30), target="555")
        self.check()
        self.assertEqual(self.channel.send.call_args.args[0], "<@555> reminder to eat")
        self.assertFalse(self.channel.send.call_args.kwargs["allowed_mentions"].everyone)

    def test_old_reminder_is_retired_unsent(self) -> None:
        reminder = self.create(datetime.timedelta(days=400))
        self.check()
        self.user.send.assert_not_awaited()
        reminder.refresh_from_db()
        self.assertTrue(reminder.isComplete)

    def test_repeating_reminder_moves_to_the_future(self) -> None:
        reminder = self.create(datetime.timedelta(minutes=5), frequency=datetime.timedelta(minutes=2))
        self.check()
        reminder.refresh_from_db()
        self.assertFalse(reminder.isComplete)
        self.assertGreater(reminder.time, datetime.datetime.now(tz=UTC))

    def test_failures_do_not_stop_other_reminders(self) -> None:
        closed = self.create(datetime.timedelta(minutes=3))
        outage = self.create(datetime.timedelta(minutes=2))
        fine = self.create(datetime.timedelta(minutes=1))
        self.user.send.side_effect = [
            http_error(discord.Forbidden, 403), http_error(discord.DiscordServerError, 503), None,
        ]
        self.check()
        for reminder, complete in ((closed, True), (outage, False), (fine, True)):
            reminder.refresh_from_db()
            self.assertEqual(reminder.isComplete, complete)


class ChoicesTestCase(TransactionTestCase):
    def choose(self, content: str) -> str:
        message = make_message(content)
        message.reference, message.delete = None, AsyncMock()
        async_to_sync(choices)(message)
        message.delete.assert_awaited_once()
        return sent(message)

    def test_new_options(self) -> None:
        for content in (",choose a, b", ",choose a,b"):
            self.assertRegex(self.choose(content), r"^Choosing from these options:\na, +b\nChose:\n ?[ab]$")

    def test_saved_options(self) -> None:
        message = make_message(",choices lunch pho,ramen")
        message.delete = AsyncMock()
        async_to_sync(saveChoices)(message)
        for content in (",choose", ",choose lunch"):
            self.assertRegex(self.choose(content), r"options:\npho, ramen\nChose:\n(pho|ramen)$")

    def test_nothing_saved(self) -> None:
        for content in (",choose", ",choose lunch"):
            self.assertIn("No saved choices", self.choose(content))

    def test_reply_drops_the_last_choice(self) -> None:
        message = make_message(",choose")
        message.delete = AsyncMock()
        old = MagicMock(content="Choosing from these options:\na, b\nChose:\na")
        message.channel.fetch_message = AsyncMock(return_value=old)
        async_to_sync(choices)(message)
        self.assertEqual(sent(message), "Choosing from these options:\nb\nChose:\nb")


class GuessTheHeroTestCase(TransactionTestCase):
    def setUp(self) -> None:
        self.game = GuessTheHero.objects.create(guild_id="222", message_id="7", hero_name="Axe")

    def test_slash_guess_answers_the_interaction_once(self) -> None:
        for hero in ("Lina", "Axe", "Axe"):  # wrong, right, already guessed
            interaction = MagicMock(guild_id=222)
            interaction.channel.send = AsyncMock(return_value=MagicMock(add_reaction=AsyncMock()))
            interaction.response.send_message = AsyncMock()
            async_to_sync(guessHero)(interaction, hero)
            interaction.response.send_message.assert_awaited_once()
        self.game.refresh_from_db()
        self.assertEqual((self.game.guessed, self.game.guess_count), (True, 1))

    def test_reply_guesses_count_towards_that_game(self) -> None:
        for content in ("lina", "axe"):
            message = make_message(content)
            message.id, message.attachments, message.reference.message_id = 99, [], 7
            message.reply, message.add_reaction = AsyncMock(), AsyncMock()
            async_to_sync(guessTheHeroHandler)(message)
        self.assertIn("in 1 guesses", message.reply.call_args.args[0])
        self.game.refresh_from_db()
        self.assertEqual((self.game.guessed, self.game.guess_count), (True, 1))


class SummaryTestCase(TransactionTestCase):
    def test_times_use_the_members_zone(self) -> None:
        WeightedGuildActivity.objects.create(
            guild=Guild.objects.create(guild_id="222"), activity=30, channel_id="3", startingMessage="9"
        )
        WeightedGuildActivity.objects.update(dateTime=datetime.datetime(2026, 1, 1, 20, tzinfo=UTC))
        Member.objects.create(member_id="111", time_zone=TimeZone.objects.create(time_zone="Asia/Bangkok"))
        message = make_message(",summary")
        async_to_sync(handleSummary)(message)
        content = message.channel.send.call_args.kwargs["content"]
        self.assertEqual(content, "At 03:00 on 02-01-2026 https://discord.com/channels/222/3/9")
