from collections.abc import Iterable

from storage.models import ListOfChoices, Item, Member
from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart

@sync_to_async
def getRecentChoice(uid: int | str, name: str | None = None) -> list[str] | None:
    if name is None:
        qs = ListOfChoices.objects.filter(member__member_id=uid).order_by('-last_used')
    else:
        qs = ListOfChoices.objects.filter(member__member_id=uid, name=name).order_by('-last_used')
    if (qs.count() > 0):
        return [item.name for item in qs[0].item_set.all()]
    else:
        return None

@sync_to_async
def setRecentChoice(uid: int | str, list: Iterable[str], name: str | None = None) -> bool:
    member, member_created = Member.objects.get_or_create(member_id=uid)
    list_of_choices = ListOfChoices(member=member, name=name)
    list_of_choices.save()
    for choice in list:
        item = Item(list=list_of_choices, name=str(choice))
        item.save()
    return True
