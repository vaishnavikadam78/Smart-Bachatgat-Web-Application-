from rest_framework import serializers


class GroupReminderPayloadSerializer(serializers.Serializer):
    group_id = serializers.IntegerField()
    title = serializers.CharField(trim_whitespace=False, allow_blank=True)
    message = serializers.CharField(trim_whitespace=False, allow_blank=True)
