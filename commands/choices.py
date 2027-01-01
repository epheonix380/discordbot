import random

import discord

from helpers.choiceStore import getRecentChoice, setRecentChoice


async def saveChoices(message: discord.Message) -> None:
    instructions = message.content.split(" ")
    name = instructions[1]
    choices_string = " ".join(instructions[2::])
    choices = choices_string.split(",")
    await setRecentChoice(uid=message.author.id, list=choices, name=name)
    await message.channel.send(f"Successfully added choices named {name}")
    await message.delete()


def describeChoice(options: list[str]) -> str:
    # Replying to this message with ,choose reads the options and the choice back
    # from these lines.
    return f"Choosing from these options:\n{', '.join(options)}\nChose:\n{random.choice(options)}"


async def choices(message: discord.Message) -> None:
    words = message.content.split(" ")
    if message.reference is not None and message.reference.message_id is not None:
        oldMessage = await message.channel.fetch_message(message.reference.message_id)
        lines = oldMessage.content.splitlines()
        options = lines[1].split(", ")
        if len(options) > 1:
            options.remove(lines[3])
            await message.channel.send(describeChoice(options))
        else:
            await message.channel.send("List is only 1 long, cannot remove anymore items")
    elif len(message.content) <= 9 or (len(words) == 2 and "," not in words[1]):
        name = words[1] if len(words) == 2 and words[1] else None
        recent = await getRecentChoice(uid=message.author.id, name=name)
        if recent:
            await message.channel.send(describeChoice(recent))
        else:
            await message.channel.send("No saved choices found, use ,choices <name> <options> to save some")
    else:
        options = message.content[8::].split(",")
        await setRecentChoice(uid=message.author.id, list=options)
        await message.channel.send(describeChoice(options))
    await message.delete()
