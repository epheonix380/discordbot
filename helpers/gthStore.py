from storage.models import GuessTheHero
from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart

@sync_to_async
def setHeroImage(guild_id: int | str, image_url: str, id: int | str, user_id: int | str) -> str:
    gth = GuessTheHero(guild_id=guild_id,image_url=image_url,message_id=id, user_id=user_id)
    gth.save()
    return str(gth.pk)

@sync_to_async
def setHeroName(pk: int | str, hero_name: str) -> None:
    gth = GuessTheHero.objects.get(pk=pk)
    gth.hero_name = hero_name
    gth.save()

@sync_to_async
def setHeroNameViaUserId(user_id: int | str, hero_name: str) -> bool:
    qs = GuessTheHero.objects.filter(user_id=user_id).order_by("-created_at")
    if (qs.count() > 0):
        gth = qs[0]
        gth.hero_name = hero_name
        gth.save()
        return True
    else:
        return False

@sync_to_async
def setMsgId(pk: int | str, message_id: int | str) -> None:
    gth = GuessTheHero.objects.get(pk=pk)
    gth.message_id = message_id
    gth.save()

@sync_to_async
def setHeroGuessed(guild_id: int | str) -> None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        pk = qs[0].pk
        gth = GuessTheHero.objects.get(pk=pk)
        gth.guessed = True
        gth.save()

@sync_to_async
def setHeroGuessedViaMsgId(guild_id: int | str, message_id: int | str) -> None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id, message_id=message_id)
    if (qs.count() > 0):
        pk = qs[0].pk
        gth = GuessTheHero.objects.get(pk=pk)
        gth.guessed = True
        gth.save()

@sync_to_async
def addGuessCount(guild_id: int | str) -> None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    gth = qs.first()
    if gth is not None:
        count = gth.guess_count
        gth.guess_count = count + 1
        gth.save()
    
@sync_to_async
def addGuessCountViaMsgId(guild_id: int | str, message_id: int | str) -> None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id, message_id=message_id).order_by("-created_at")
    gth = qs.first()
    if gth is not None:
        count = gth.guess_count
        gth.guess_count = count + 1
        gth.save()
    
@sync_to_async
def addClueCount(guild_id: int | str) -> None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    gth = qs.first()
    if gth is not None:
        count = gth.clue_count
        gth.clue_count = count + 1
        gth.save()

@sync_to_async
def getHeroGuessCount(guild_id: int | str) -> int:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return qs[0].guess_count
    else:
        return False
    
@sync_to_async
def getHeroGuessCountViaMsgId(guild_id: int | str, message_id: int | str) -> int:
    qs = GuessTheHero.objects.filter(guild_id=guild_id, message_id=message_id)
    if (qs.count() > 0):
        return qs[0].guess_count
    else:
        return False
    
@sync_to_async
def getHeroClueCount(guild_id: int | str) -> int:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return qs[0].clue_count
    else:
        return False

@sync_to_async
def getHeroGuessed(guild_id: int | str) -> bool:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return qs[0].guessed
    else:
        return False
    
@sync_to_async
def getHeroGuessedViaMsgId(guild_id: int | str, message_id: int | str) -> bool:
    qs = GuessTheHero.objects.filter(guild_id=guild_id,message_id=message_id)
    if (qs.count() > 0):
        return qs[0].guessed
    else:
        return False

@sync_to_async
def getHeroName(guild_id: int | str) -> str | None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return str(qs[0].hero_name)
    else:
        return None

@sync_to_async
def getHeroNameViaMsgId(guild_id: int | str, message_id: int | str) -> str | None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id, message_id=message_id)
    if (qs.count() > 0):
        return str(qs[0].hero_name)
    else:
        return None

@sync_to_async
def getHeroImage(guild_id: int | str) -> str | None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return str(qs[0].image_url)
    else:
        return None
    
@sync_to_async
def getHeroReady(guild_id: int | str) -> bool | None:
    qs = GuessTheHero.objects.filter(guild_id=guild_id).order_by("-created_at")
    if (qs.count() > 0):
        return str(qs[0].hero_name)==""
    else:
        return None
