import datetime

import discord
import pytz

from helpers.statsStore import getEvents
from helpers.timeStrore import getDefaultTimezone, getFormat


async def handleSummary(message: discord.Message) -> None:
    if message.guild is None:
        return
    instructions = message.content.split(" ")
    quantity = 5
    msgContent = []
    if (len(instructions)>1):
        quantity = int(instructions[1])
    events = await getEvents(message.guild.id, quantity)
    if (events is not None):
        timeFormat = await getFormat(message.author.id)
        zoneName = await getDefaultTimezone(message.author.id)
        zone = datetime.timezone.utc if zoneName is None else pytz.timezone(zoneName)
        for event in events:
            dateTime: datetime.datetime = event['dateTime'].astimezone(zone)
            msgContent.append(f"At {dateTime.strftime(timeFormat)} https://discord.com/channels/{message.guild.id}/{event['channel_id']}/{event['startingMessage']}")
        content = "\n".join(msgContent)
        await message.channel.send(content=content)
    else:
        await message.channel.send("No summaries for now, check back later!")
