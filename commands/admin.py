import discord

from helpers.guildStore import (
    getGuessTheHeroChannel,
    getNSFWChannel,
    setGuessTheHeroChannel,
    setNSFWChannel,
)

USAGE = "Use `,admin nsfw [#channel]` or `,admin guessTheHero [#channel]`"


async def admin(message: discord.Message) -> None:
    # Webhooks post as a User, which has no server permissions at all.
    if not (
        isinstance(message.author, discord.Member)
        and message.author.guild_permissions.manage_guild
    ):
        await message.channel.send(
            "You need the Manage Server permission to use ,admin"
        )
        return

    instruction = message.content.split()
    setting = instruction[1] if len(instruction) > 1 else None
    if setting == "nsfw":
        getChannel, setChannel = getNSFWChannel, setNSFWChannel
    elif setting == "guessTheHero":
        getChannel, setChannel = getGuessTheHeroChannel, setGuessTheHeroChannel
    else:
        await message.channel.send(USAGE)
        return

    if len(instruction) == 2:
        channel = await getChannel(message.author.guild.id)
        if channel is None:
            channel = f"No {setting} channel found, please use ,admin {setting} <channel id> to set the channel"
        await message.channel.send(channel)
    else:
        await setChannel(message.author.guild.id, instruction[2])
