import asyncio
import logging
from typing import Any, Optional, Union

import requests

logger = logging.getLogger(__name__)

HEROES_URL = "https://api.opendota.com/api/heroes"
# Discord drops an interaction that is not answered within 3 seconds.
TIMEOUT_SECONDS = 2

_heroes: list[dict[str, Any]] = []


def _fetch() -> list[dict[str, Any]]:
    response = requests.get(HEROES_URL, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


async def getHeroes() -> list[dict[str, Any]]:
    """Every Dota 2 hero, or an empty list while OpenDota is unavailable.

    Fetched on first use and then kept. A failure is not kept, so the next call
    tries again.
    """
    global _heroes
    if not _heroes:
        try:
            _heroes = await asyncio.to_thread(_fetch)
        except requests.RequestException as e:
            logger.warning("Could not load heroes from OpenDota: %s", e)
    return _heroes


async def getHeroNames() -> list[str]:
    return [hero["localized_name"] for hero in await getHeroes()]


async def getHeroField(hero_name: str, field: str) -> Optional[Union[str, int]]:
    """One property of a hero, such as primary_attr, attack_type or legs."""
    for hero in await getHeroes():
        if hero["localized_name"] == hero_name:
            return hero[field]
    return None
