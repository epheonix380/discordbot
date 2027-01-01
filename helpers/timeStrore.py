from typing import Any

from storage.models import TimeZone, Member, MemberTimeZoneMap
from helpers.db import sync_to_async  # resilient wrapper: reconnects after a Postgres restart
from storage.serializers import TimeMapSerializer

@sync_to_async
def getFormat(uid: int | str) -> str:
    qs = Member.objects.filter(member_id=uid) 
    if (qs.count() > 0):
        return str(qs[0].time_format)
    else:
        return "%H:%M on %d-%m-%Y"

@sync_to_async
def setFormat(uid: int | str, time_format: str) -> bool:
    member, created = Member.objects.update_or_create(member_id=uid,defaults={
        "time_format":time_format})
    return created

@sync_to_async
def getDefaultTimezone(uid: int | str) -> str | None:
    qs = Member.objects.filter(member_id=uid) 
    if (qs.count() > 0):
        if (qs[0].time_zone is not None):
            return str(qs[0].time_zone.time_zone)
        else:
            return None
    else:
        return None

@sync_to_async
def setDefaultTimezone(uid: int | str, timezone: str) -> bool:
    time_zone, timeCreate = TimeZone.objects.update_or_create(time_zone=str(timezone))
    member, created = Member.objects.update_or_create(member_id=uid,defaults={
        'time_zone':time_zone
    })
    return created

@sync_to_async
def addTimezone(uid: int | str, timezone: str) -> str:
    member, memberCreated = Member.objects.get_or_create(member_id=uid)
    time_zone, timeCreated = TimeZone.objects.update_or_create(time_zone=str(timezone))
    timeMap, timeMapCreated = MemberTimeZoneMap.objects.get_or_create(member=member, time_zone=time_zone)
    return "added" if timeMapCreated else "exists"

@sync_to_async
def removeTimezone(uid: int | str, timezone: str) -> bool:
    time_zone, timeCreated = TimeZone.objects.update_or_create(time_zone=str(timezone))
    member, memberCreated = Member.objects.get_or_create(member_id=uid)
    qs = MemberTimeZoneMap.objects.filter(member=member, time_zone=time_zone)
    if (qs.count()>0):
        qs[0].delete()
        return True
    return False

@sync_to_async
def getTimezones(uid: int | str) -> list[dict[str, Any]]:
    member, memberCreated = Member.objects.get_or_create(member_id=uid)
    qs = MemberTimeZoneMap.objects.filter(member=member)
    data = list(TimeMapSerializer(qs,many=True).data)
    return data
