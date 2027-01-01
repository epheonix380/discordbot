from unittest.mock import AsyncMock, MagicMock, patch
from asgiref.sync import async_to_sync
from django.test import TestCase, TransactionTestCase
from storage.models import Guild, Member, MemberTimeZoneMap, TimeZone
from django.core.exceptions import ValidationError
from django.db.utils import IntegrityError
from commands.time import _match_timezone, timeHandler
from helpers.timeStrore import addTimezone

# Create your tests here.

class GuildTestCase(TestCase):
    def setUp(self) -> None:
        Guild.objects.create(guild_id="123456789123456789")

    def test_guild_success_create(self) -> None:
        tz = Guild.objects.create(guild_id="987654321987654321")
        self.assertEqual(str(tz.guild_id), "987654321987654321")

    def test_guild_failure_create(self) -> None:
        with self.assertRaises(IntegrityError):
            tz = Guild.objects.create(guild_id="123456789123456789")
            Guild.full_clean(tz)

class TimeZoneTestCase(TestCase):
    def setUp(self) -> None:
        TimeZone.objects.create(time_zone="America/Vancouver")

    def test_timezone_success_create(self) -> None:
        tz = TimeZone.objects.create(time_zone="Asia/Bangkok")
        self.assertEqual(str(tz.time_zone), "Asia/Bangkok")

    def test_timezone_failure_create(self) -> None:
        tz = TimeZone.objects.create(time_zone="ClearlyWrong/ThisDoesntExist")
        with self.assertRaises(ValidationError):
            TimeZone.full_clean(tz)

class MemberTestCase(TestCase):
    def setUp(self) -> None:
        Member.objects.create(member_id="123456789123456789")

    def test_member_success_create(self) -> None:
        tz = Member.objects.create(member_id="987654321987654321")
        self.assertEqual(str(tz.member_id), "987654321987654321")

    def test_member_failure_create(self) -> None:
        with self.assertRaises(IntegrityError):
            tz = Member.objects.create(member_id="123456789123456789")
            Member.full_clean(tz)


# TransactionTestCase, because helpers.db closes the connection around each call.
# On Postgres that would kill the transaction TestCase wraps every test in.
class TimeAddCommandTestCase(TransactionTestCase):
    def _make_message(self, content: str, author_id: int = 123456789123456789) -> MagicMock:
        message = MagicMock()
        message.content = content
        message.author = MagicMock()
        message.author.id = author_id
        message.channel = MagicMock()
        message.channel.send = AsyncMock()
        message.delete = AsyncMock()
        return message

    def test_time_add_typo_city_returns_error_and_does_not_persist(self) -> None:
        message = self._make_message(",time add sydneny")
        async_to_sync(timeHandler)(message)

        message.channel.send.assert_awaited_once()
        sent_text = message.channel.send.call_args.args[0]
        self.assertNotEqual(sent_text, "Added!")
        self.assertIn("sydneny", sent_text)
        self.assertFalse(TimeZone.objects.filter(time_zone="").exists())
        self.assertEqual(MemberTimeZoneMap.objects.count(), 0)

    def test_time_add_missing_city_returns_error_and_does_not_persist(self) -> None:
        message = self._make_message(",time add")
        async_to_sync(timeHandler)(message)

        message.channel.send.assert_awaited_once()
        sent_text = message.channel.send.call_args.args[0]
        self.assertNotEqual(sent_text, "Added!")
        self.assertEqual(TimeZone.objects.count(), 0)
        self.assertEqual(MemberTimeZoneMap.objects.count(), 0)

    def test_time_add_valid_city_succeeds_and_persists(self) -> None:
        message = self._make_message(",time add sydney")
        async_to_sync(timeHandler)(message)

        message.channel.send.assert_awaited_once_with("Added!")
        self.assertTrue(
            MemberTimeZoneMap.objects.filter(
                member__member_id="123456789123456789",
                time_zone__time_zone="Australia/Sydney",
            ).exists()
        )

    def test_time_add_valid_multiword_and_extra_space_city_succeeds(self) -> None:
        msg1 = self._make_message(",time add New York")
        async_to_sync(timeHandler)(msg1)
        msg1.channel.send.assert_awaited_once_with("Added!")
        self.assertTrue(
            MemberTimeZoneMap.objects.filter(
                member__member_id="123456789123456789",
                time_zone__time_zone="America/New_York",
            ).exists()
        )

        msg2 = self._make_message(",time add  London")
        async_to_sync(timeHandler)(msg2)
        msg2.channel.send.assert_awaited_once_with("Added!")
        self.assertTrue(
            MemberTimeZoneMap.objects.filter(
                member__member_id="123456789123456789",
                time_zone__time_zone="Europe/London",
            ).exists()
        )

    def test_match_timezone_single_pass_priority_and_invalid(self) -> None:
        self.assertIsNone(_match_timezone(""))
        self.assertIsNone(_match_timezone(None))
        self.assertIsNone(_match_timezone("sydneny"))
        self.assertEqual(_match_timezone("UTC"), "UTC")
        self.assertEqual(_match_timezone("America/New_York"), "America/New_York")
        self.assertEqual(_match_timezone("Sydney"), "Australia/Sydney")
        self.assertEqual(_match_timezone("sydn"), "Australia/Sydney")
        self.assertEqual(_match_timezone("York"), "America/New_York")
        # Verify priority order explicitly: exact > /{city} suffix > substring
        with patch(
            "commands.time.all_timezones",
            ["Region/MyCitySub", "Region/City", "City"],
        ):
            self.assertEqual(_match_timezone("city"), "City")
        with patch(
            "commands.time.all_timezones",
            ["Region/MyCitySub", "Region/City"],
        ):
            self.assertEqual(_match_timezone("city"), "Region/City")
        with patch(
            "commands.time.all_timezones",
            ["Region/MyCitySub"],
        ):
            self.assertEqual(_match_timezone("city"), "Region/MyCitySub")

    def test_time_add_duplicate_city_returns_helpful_message(self) -> None:
        msg1 = self._make_message(",time add sydney")
        async_to_sync(timeHandler)(msg1)
        msg1.channel.send.assert_awaited_once_with("Added!")

        msg2 = self._make_message(",time add sydney")
        async_to_sync(timeHandler)(msg2)
        msg2.channel.send.assert_awaited_once_with(
            "**sydney** (Australia/Sydney) is already in your timezones."
        )
        self.assertEqual(MemberTimeZoneMap.objects.count(), 1)

    def test_add_timezone_helper_returns_added_then_exists(self) -> None:
        self.assertEqual(
            async_to_sync(addTimezone)("123456789123456789", "Australia/Sydney"),
            "added",
        )
        self.assertEqual(
            async_to_sync(addTimezone)("123456789123456789", "Australia/Sydney"),
            "exists",
        )
        self.assertEqual(TimeZone.objects.count(), 1)
        self.assertEqual(MemberTimeZoneMap.objects.count(), 1)