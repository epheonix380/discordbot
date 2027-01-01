from typing import Any

from storage.models import GameVersion, GameVersionSubscriptions, Channel, Guild
from storage.serializers import GameSerializer, GameSubscriptionSerializer
from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart

@sync_to_async
def getOrCreate(appid: str, channelid: int | str, guildid: int | str) -> tuple[dict[str, Any], bool]:
    qs, wasCreated = GameVersion.objects.get_or_create(appid=appid)
    guild, z = Guild.objects.get_or_create(guild_id=guildid)
    channel, y = Channel.objects.get_or_create(channel_id=channelid, guild=guild)
    game, x = GameVersionSubscriptions.objects.get_or_create(game=qs, channel=channel)
    data = GameSerializer(qs).data
    guild.save()
    channel.save()
    game.save()
    return data, wasCreated

@sync_to_async
def updateCurrentVersion(appid: str, version: str | None, patchVersion: str | None = None, name: str | None = None) -> None:
    qs = GameVersion.objects.get(appid=appid)
    if(name is not None):
        qs.name = name
    if(patchVersion is not None):
        qs.patchVersion = patchVersion
    qs.version = version
    qs.save()

@sync_to_async
def getAllGames() -> list[dict[str, Any]]:
    qs = GameVersion.objects.all()
    data = list(GameSerializer(qs, many=True).data)
    return data

@sync_to_async
def getAllGamesForChannel(channelid: int | str) -> list[dict[str, Any]]:
    qs = GameVersionSubscriptions.objects.filter(channel__channel_id=channelid)
    data = list(GameSubscriptionSerializer(qs, many=True).data)
    return data

@sync_to_async
def getAllChannelsForGame(appid: str) -> list[dict[str, Any]]:
    qs = GameVersionSubscriptions.objects.filter(game__appid=appid)
    data = list(GameSubscriptionSerializer(qs, many=True).data)
    return data
