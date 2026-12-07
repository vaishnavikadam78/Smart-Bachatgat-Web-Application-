from rest_framework import serializers


class DepositPayloadSerializer(serializers.Serializer):
    member_id = serializers.IntegerField()
    group_id = serializers.IntegerField()
    amount = serializers.FloatField()
    date = serializers.DateField()
    description = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
        default='Monthly Savings',
    )


class LoanCreatePayloadSerializer(serializers.Serializer):
    member_id = serializers.IntegerField()
    group_id = serializers.IntegerField()
    amount = serializers.FloatField()
    interest_rate = serializers.FloatField(default=2.0)
    disbursed_date = serializers.DateField()
    due_date = serializers.DateField(required=False, allow_null=True)


class LoanApplyPayloadSerializer(serializers.Serializer):
    amount = serializers.FloatField()
    purpose = serializers.CharField(trim_whitespace=False, allow_blank=True)
    tenure_months = serializers.IntegerField(default=6)
    documents = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)
    notes = serializers.CharField(required=False, allow_null=True, allow_blank=True, trim_whitespace=False)


class RepaymentPayloadSerializer(serializers.Serializer):
    loan_id = serializers.IntegerField()
    member_id = serializers.IntegerField()
    installment_amount = serializers.FloatField()
    payment_date = serializers.DateField()


class OptionalGroupQuerySerializer(serializers.Serializer):
    group_id = serializers.IntegerField(required=False)


class PaymentCreatePayloadSerializer(serializers.Serializer):
    amount = serializers.FloatField()
    payment_type = serializers.CharField(trim_whitespace=False, allow_blank=True)
    payment_mode = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
    )
    purpose = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
        default='Monthly Savings',
    )
    notes = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        trim_whitespace=False,
    )
