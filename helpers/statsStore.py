import datetime
from collections.abc import Iterable
from typing import Any

import discord
import xlsxwriter
from django.db import transaction

from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart
from storage.models import Guild, GuildActivity, Member, MemberGuildActivity, WeightedGuildActivity
from storage.serializers import WeightedGuildActivitySerializer

total_msg = 25

@sync_to_async
def addGuildActivity(guild_id: int | str, message: discord.Message, is_nsfw: int) -> bool | None:
    guild = Guild.objects.filter(guild_id=guild_id).first()
    if guild is None:
        return None
    now = datetime.datetime.now(tz=datetime.timezone.utc)
    word_count = len(message.content.split())
    ga, isCreated = GuildActivity.objects.get_or_create(guild=guild, date=now.date())
    member, _ = Member.objects.get_or_create(member_id=message.author.id)
    gma, _ = MemberGuildActivity.objects.get_or_create(guild=guild, member=member, date=now.date())
    with transaction.atomic():
        for row in (ga, gma):
            row.activity += 1
            row.word_count += word_count
            row.image_count += len(message.attachments)
            row.nsfw_count += max(is_nsfw, 0)
            row.save()

    wga = WeightedGuildActivity.objects.filter(guild=guild, channel_id=message.channel.id).order_by("-dateTime").first()
    if wga is None:
        WeightedGuildActivity.objects.create(guild=guild, startingMessage=message.id, channel_id=message.channel.id, activity=1)
    else:
        minutes = (now - wga.dateTime).total_seconds() / 60
        if abs(minutes * 4) > wga.activity or minutes > 20:
            wga.delete()
            wga = WeightedGuildActivity(guild=guild, startingMessage=message.id, activity=0, channel_id=message.channel.id)
        wga.activity += 1
        wga.endingMessage = str(message.id)
        wga.save()
    return isCreated

def writeReport(filename: str, days: Iterable[GuildActivity | MemberGuildActivity]) -> str:
    workbook = xlsxwriter.Workbook(filename)
    worksheet = workbook.add_worksheet()
    for column, title in enumerate(("Date", "Messages Sent", "Words used", "Images Posted", "NSFW Images")):
        worksheet.write_string(0, column, title)
    for row, day in enumerate(days, start=1):
        worksheet.write_string(row, 0, f"{day.date.day}/{day.date.month}/{day.date.year}")
        for column, count in enumerate((day.activity, day.word_count, day.image_count, day.nsfw_count), start=1):
            worksheet.write_number(row, column, count)
    workbook.close()
    return filename

@sync_to_async
def getGuildActivity(guild_id: int | str) -> str:
    qs = GuildActivity.objects.filter(guild__guild_id=guild_id).order_by("-date")
    return writeReport("GuildActivity.xlsx", qs)

@sync_to_async
def getIndividualGuildID(guild_id: int | str, member_id: int | str) -> str:
    qs = MemberGuildActivity.objects.filter(guild__guild_id=guild_id, member__member_id=member_id).order_by("-date")
    return writeReport("MemberActivity.xlsx", qs)

@sync_to_async
def getEvents(guild_id: int | str, quantity: int) -> list[dict[str, Any]] | None:
    qs = WeightedGuildActivity.objects.filter(guild__guild_id=guild_id, activity__gte=total_msg).order_by("-dateTime")[0:quantity]
    if (qs.count() > 0):
        data = list(WeightedGuildActivitySerializer(qs, many=True).data)
        return data
    else:
        return None
