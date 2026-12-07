from rest_framework import serializers

from core.passwords import hash_password, verify_password


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField()
    username = serializers.CharField()
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    password = serializers.CharField(trim_whitespace=False, write_only=True)
    role = serializers.ChoiceField(choices=('admin', 'leader', 'member'))
    phone = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    group_id = serializers.IntegerField(required=False, allow_null=True)


class MemberRegisterSerializer(serializers.Serializer):
    name = serializers.CharField()
    phone = serializers.CharField()
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    aadhar_last4 = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    occupation = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    address = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)
    invite_code = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    group_id = serializers.IntegerField(required=False, allow_null=True)
    group_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class LeaderRegisterSerializer(serializers.Serializer):
    name = serializers.CharField()
    phone = serializers.CharField()
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    group_id = serializers.IntegerField(required=False, allow_null=True)
    group_name = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    username = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    password = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
    )


class InviteCodeSerializer(serializers.Serializer):
    code = serializers.CharField()


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class OTPVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField()


class PasswordResetSerializer(OTPVerifySerializer):
    new_password = serializers.CharField(trim_whitespace=False, write_only=True)


class UserSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    username = serializers.CharField()
    email = serializers.CharField(allow_null=True)
    phone = serializers.CharField(allow_null=True)
    role = serializers.CharField()
    is_active = serializers.BooleanField(allow_null=True)
    group_id = serializers.IntegerField(allow_null=True)
    group_name = serializers.CharField(allow_null=True)
    member_id = serializers.CharField(allow_null=True)


class ProfileSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False)
    member_id = serializers.CharField(required=False)
    name = serializers.CharField()
    phone = serializers.CharField(required=False, allow_null=True)
    email = serializers.CharField(required=False, allow_null=True)
    address = serializers.CharField(required=False, allow_null=True)
    group_id = serializers.IntegerField(allow_null=True)
    group_name = serializers.CharField(allow_null=True)
    leader_id = serializers.IntegerField(allow_null=True)
    leader_name = serializers.CharField(allow_null=True)
    total_savings = serializers.FloatField(allow_null=True)
    total_loans = serializers.FloatField(allow_null=True)
    status = serializers.CharField(allow_null=True)
    join_date = serializers.CharField(required=False, allow_null=True)
    created_at = serializers.CharField(required=False, allow_null=True)
