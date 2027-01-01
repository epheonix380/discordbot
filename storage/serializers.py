import datetime

from rest_framework import serializers

from .models import (
    Channel,
    GameVersion,
    GameVersionSubscriptions,
    Guild,
    Member,
    MemberGymDay,
    MemberTimeZoneMap,
    TimeZone,
    WeightedGuildActivity,
)

class TimezoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeZone
        fields = ['time_zone']

class TimeMapSerializer(serializers.ModelSerializer):
    time_zone = serializers.SerializerMethodField()
    class Meta:
        model = MemberTimeZoneMap
        fields = ['time_zone']
    def get_time_zone(self, obj: MemberTimeZoneMap) -> str:
        return str(obj.time_zone.time_zone)
    
class GameSerializer(serializers.ModelSerializer):
    class Meta:
        model = GameVersion
        fields = '__all__'




class WeightedGuildActivitySerializer(serializers.ModelSerializer):
    dateTime = serializers.SerializerMethodField()
    def get_dateTime(self, obj: WeightedGuildActivity) -> datetime.datetime:
        return obj.dateTime

    class Meta:
        model = WeightedGuildActivity
        fields = ['dateTime','channel_id','startingMessage']
        
class MemberSerializer(serializers.ModelSerializer):
    time_zone: "serializers.SlugRelatedField[TimeZone]" = serializers.SlugRelatedField(slug_field="time_zone", read_only=True)
    class Meta:
        model=Member
        fields = ['member_id',"isGym", "gymCheckinTime", "lastGymCheckinDate","time_zone"]

class MemberGymDaySerializer(serializers.ModelSerializer):
    member = MemberSerializer(read_only=True)
    date = serializers.DateField(read_only=True)
    class Meta:
        model=MemberGymDay
        fields = ["member","date","isGym"]

class ChannelSerializer(serializers.ModelSerializer):
    guild: "serializers.SlugRelatedField[Guild]" = serializers.SlugRelatedField(slug_field="guild_id", read_only=True)
    class Meta:
        model = Channel
        fields = ["channel_id", "guild"]

class GameSubscriptionSerializer(serializers.ModelSerializer):
    game = GameSerializer(read_only=True)
    channel = ChannelSerializer(read_only=True)
    class Meta:
        model = GameVersionSubscriptions
        fields = ['game', 'channel']
    
