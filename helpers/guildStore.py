from storage.models import Guild
from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart

@sync_to_async
def getNSFWChannel(uid: int | str) -> str | None:
    qs = Guild.objects.filter(guild_id=uid) 
    if (qs.count() > 0 and qs[0].nsfw_channel is not None):
        return f"<#{str(qs[0].nsfw_channel)}>"
    else:
        return None

@sync_to_async
def setNSFWChannel(uid: int | str, channelID: str) -> bool:
    member, created = Guild.objects.update_or_create(guild_id=uid,defaults={
        'nsfw_channel':str(channelID)[2:-1:1]
    })
    return created

@sync_to_async
def getGuessTheHeroChannel(uid: int | str) -> str | None:
    qs = Guild.objects.filter(guild_id=uid) 
    if (qs.count() > 0 and qs[0].guess_the_hero is not None):
        return f"<#{str(qs[0].guess_the_hero)}>"
    else:
        return None

@sync_to_async
def setGuessTheHeroChannel(uid: int | str, channelID: str) -> bool:
    member, created = Guild.objects.update_or_create(guild_id=uid,defaults={
        'guess_the_hero':str(channelID)[2:-1:1]
    })
    return created
