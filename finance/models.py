from django.db import models
from django.db.models.functions import Now

from core.models import TimestampWithoutTimeZoneField


class Deposit(models.Model):
    id = models.AutoField(primary_key=True)
    member = models.ForeignKey(
        'core.Member',
        on_delete=models.PROTECT,
        related_name='deposits',
        db_column='member_id',
    )
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.PROTECT,
        related_name='deposits',
        db_column='group_id',
    )
    amount = models.FloatField()
    date = models.DateField()
    description = models.CharField(max_length=200, blank=True, null=True)
    recorded_by = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='recorded_deposits',
        db_column='recorded_by',
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'deposits'
        managed = False


class Loan(models.Model):
    id = models.AutoField(primary_key=True)
    loan_id = models.CharField(max_length=10, unique=True)
    member = models.ForeignKey(
        'core.Member',
        on_delete=models.PROTECT,
        related_name='loans',
        db_column='member_id',
    )
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.PROTECT,
        related_name='loans',
        db_column='group_id',
    )
    amount = models.FloatField()
    interest_rate = models.FloatField(blank=True, null=True)
    disbursed_date = models.DateField()
    due_date = models.DateField(blank=True, null=True)
    amount_paid = models.FloatField(blank=True, null=True)
    balance = models.FloatField()
    status = models.CharField(max_length=20, blank=True, null=True)
    approved_by = models.ForeignKey(
        'core.User',
        on_delete=models.SET_NULL,
        related_name='approved_loans',
        db_column='approved_by',
        blank=True,
        null=True,
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())
    notes = models.TextField(blank=True, null=True)
    loan_state = models.CharField(max_length=50, blank=True, null=True, db_default='Active')

    class Meta:
        db_table = 'loans'
        managed = False


class Payment(models.Model):
    id = models.AutoField(primary_key=True)
    transaction_id = models.CharField(max_length=30, unique=True)
    member = models.ForeignKey(
        'core.Member',
        on_delete=models.PROTECT,
        related_name='payments',
        db_column='member_id',
    )
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.PROTECT,
        related_name='payments',
        db_column='group_id',
    )
    amount = models.FloatField()
    payment_type = models.CharField(max_length=20)
    payment_mode = models.CharField(max_length=30, blank=True, null=True)
    status = models.CharField(max_length=20, blank=True, null=True)
    purpose = models.CharField(max_length=100, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'payments'
        managed = False


class Repayment(models.Model):
    id = models.AutoField(primary_key=True)
    loan = models.ForeignKey(
        'finance.Loan',
        on_delete=models.PROTECT,
        related_name='repayments',
        db_column='loan_id',
    )
    member = models.ForeignKey(
        'core.Member',
        on_delete=models.PROTECT,
        related_name='repayments',
        db_column='member_id',
    )
    installment_amount = models.FloatField()
    payment_date = models.DateField()
    remaining_balance = models.FloatField()
    recorded_by = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='recorded_repayments',
        db_column='recorded_by',
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'repayments'
        managed = False
