import datetime
import logging
import re
from typing import Optional

import discord
import pytz

from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart
from helpers.timeStrore import getDefaultTimezone, getFormat
from storage.models import Member, MemberReminder

logger = logging.getLogger(__name__)

# How late a reminder may still be sent, for example after a restart. Older ones
# are retired unsent, so nobody gets a pile of reminders from long ago.
MAX_LATENESS = datetime.timedelta(hours=1)

# Reminder text comes from users, so it must not be able to ping a whole server.
SAFE_MENTIONS = discord.AllowedMentions(everyone=False, roles=False, users=True)

# Leaves room for the rest of the message in Discord's 2000 characters.
MAX_TEXT_LENGTH = 1800

USAGE = (
    "Use `,remind me to <task> in <number> days/hours/minutes` or "
    "`,remind me to <task> at <hh:mm>`. Mention someone instead of `me` to remind them."
)
NO_TIMEZONE = (
    "No default timezone found, set one first using:\n```,time default <city-name>```"
)


@sync_to_async
def getDueReminders(now: datetime.datetime) -> list[MemberReminder]:
    return list(
        MemberReminder.objects.filter(isComplete=False, time__lte=now)
        .select_related("member")
        .order_by("time")
    )


@sync_to_async
def finishReminder(reminder: MemberReminder, now: datetime.datetime) -> None:
    """Retire a reminder, or move a repeating one to its next time."""
    if reminder.frequency > datetime.timedelta(0):
        missed = (now - reminder.time) // reminder.frequency
        reminder.time += reminder.frequency * (missed + 1)
    else:
        reminder.isComplete = True
    reminder.save()


async def sendReminder(client: discord.Client, reminder: MemberReminder) -> None:
    if reminder.target is not None and reminder.origin_channel is not None:
        channel = client.get_partial_messageable(int(reminder.origin_channel))
        await channel.send(
            f"<@{reminder.target}> reminder to {reminder.reminder_text}",
            allowed_mentions=SAFE_MENTIONS,
        )
    else:
        user = await client.fetch_user(int(reminder.member.member_id))
        await user.send(f"Reminder to: {reminder.reminder_text}")


async def handleReminderCheck(client: discord.Client) -> None:
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    for reminder in await getDueReminders(now):
        if now - reminder.time > MAX_LATENESS:
            logger.warning("Reminder %s is too old to send", reminder.id)
        else:
            try:
                await sendReminder(client, reminder)
            except (discord.Forbidden, discord.NotFound) as e:
                # Closed DMs or a deleted channel: trying again will not help.
                logger.warning("Could not deliver reminder %s: %s", reminder.id, e)
            except discord.HTTPException as e:
                logger.warning("Will retry reminder %s: %s", reminder.id, e)
                continue
        await finishReminder(reminder, now)


@sync_to_async
def addReminder(
    member_id: int,
    origin_guild: int,
    origin_channel: int,
    target: Optional[str],
    reminder_text: str,
    time: datetime.datetime,
) -> None:
    member, _ = Member.objects.get_or_create(member_id=member_id)
    MemberReminder.objects.create(
        member=member,
        origin_guild=origin_guild,
        origin_channel=origin_channel,
        target=target,
        reminder_text=reminder_text,
        time=time,
    )


def parseDuration(text: str) -> datetime.timedelta:
    """Read "2 days 3 hours 5 min". Zero when there is no duration in it."""

    def amount(unit: str) -> int:
        match = re.search(rf"(\d+)\s*(?:{unit})\b", text, re.IGNORECASE)
        return int(match.group(1)) if match else 0

    return datetime.timedelta(
        days=amount("days?"),
        hours=amount("hours?|hrs?|h"),
        minutes=amount("minutes?|mins?|m"),
    )


def parseClock(text: str) -> Optional[datetime.time]:
    """Read "13:00", "1:30pm" or "1pm". None when it is not a valid time."""
    match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", text, re.IGNORECASE)
    if match is None or (match.group(2) is None and match.group(3) is None):
        return None
    hour, minute = int(match.group(1)), int(match.group(2) or 0)
    if match.group(3):
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if match.group(3).lower() == "pm" else 0)
    if hour > 23 or minute > 59:
        return None
    return datetime.time(hour=hour, minute=minute)


def nextOccurrence(
    clock: datetime.time, zone: pytz.BaseTzInfo, now: datetime.datetime
) -> datetime.datetime:
    """The next time a clock in this time zone shows this."""
    day = now.astimezone(zone).date()
    time = zone.localize(datetime.datetime.combine(day, clock))
    if time <= now:
        # Localized again rather than adding 24 hours, which is wrong across DST.
        day += datetime.timedelta(days=1)
        time = zone.localize(datetime.datetime.combine(day, clock))
    return time


DURATION_PHRASE = re.compile(
    r"\sin\s+((?:\d{1,6}\s*(?:days?|hours?|hrs?|h|minutes?|mins?|m)\b(?:\s*,)?(?:\s+and\b)?\s*)+)",
    re.IGNORECASE,
)
CLOCK_PHRASE = re.compile(
    r"\sat\s+(\d{1,2}(?::\d{2}\s*(?:am|pm)?|\s*(?:am|pm)))(?!\S)", re.IGNORECASE
)


async def handleReminderAdd(message: discord.Message) -> None:
    if message.guild is None:
        return

    async def reply(content: str) -> None:
        await message.channel.send(content, allowed_mentions=SAFE_MENTIONS)

    command = re.match(r",remind\s+(?:me|<@!?(\d+)>)(?=\s)(.*)", message.content, re.DOTALL)
    if command is None:
        return await reply(USAGE)
    target, request = command.groups()
    who = "you" if target is None else f"<@{target}>"

    if " repeat after " in request:
        return await reply("Repeating reminders are not supported yet")
    duration, clock = DURATION_PHRASE.search(request), CLOCK_PHRASE.search(request)
    if duration and clock:
        return await reply("Use either `in` or `at`, not both")
    when = duration or clock
    if when is None:
        return await reply(USAGE)

    # The time can come before or after the task, so cut it out first.
    task = re.search(r"\sto\s+(.+)", request[: when.start()] + " " + request[when.end() :], re.DOTALL)
    if task is None:
        return await reply(USAGE)
    text = task.group(1).strip()[:MAX_TEXT_LENGTH]

    if duration:
        delay = parseDuration(duration.group(1))
        if not datetime.timedelta(0) < delay <= datetime.timedelta(days=3650):
            return await reply(USAGE)
        time = datetime.datetime.now(tz=datetime.timezone.utc) + delay
        confirmation = f"I'll remind {who} in {duration.group(1).strip()} to {text}"
    else:
        parsed = parseClock(when.group(1))
        if parsed is None:
            return await reply(USAGE)
        timezone = await getDefaultTimezone(message.author.id)
        if timezone is None:
            return await reply(NO_TIMEZONE)
        time = nextOccurrence(
            parsed, pytz.timezone(timezone), datetime.datetime.now(tz=datetime.timezone.utc)
        )
        timeFormat = await getFormat(message.author.id)
        confirmation = f"I'll remind {who} at {time.strftime(timeFormat)} to {text}"

    await addReminder(
        member_id=message.author.id,
        origin_guild=message.guild.id,
        origin_channel=message.channel.id,
        target=target,
        reminder_text=text,
        time=time,
    )
    await reply(confirmation)
