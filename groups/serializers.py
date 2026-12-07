from rest_framework import serializers


class GroupPayloadSerializer(serializers.Serializer):
    name = serializers.CharField(trim_whitespace=False)
    location = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    meeting_day = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)


class MemberPayloadSerializer(serializers.Serializer):
    name = serializers.CharField(trim_whitespace=False)
    phone = serializers.CharField(trim_whitespace=False)
    group_id = serializers.IntegerField(required=False, allow_null=True)
    email = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    address = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    aadhar_no = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    occupation = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)

    def validate_name(self, value):
        if not value.split():
            raise serializers.ValidationError('Name must contain at least one non-whitespace character.')
        return value


class MeetingPayloadSerializer(serializers.Serializer):
    group_id = serializers.IntegerField(required=False, allow_null=True)
    title = serializers.CharField(trim_whitespace=False)
    agenda = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    date = serializers.DateField()
    time = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    venue = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)


class AttendancePayloadSerializer(serializers.Serializer):
    attendance = serializers.IntegerField()
    notes = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)


class SchemeStatusPayloadSerializer(serializers.Serializer):
    status = serializers.CharField(trim_whitespace=False, allow_blank=True)
    notes = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
    )
