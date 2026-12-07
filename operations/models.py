from django.db import models
from django.db.models.functions import Now

from core.models import TimestampWithoutTimeZoneField


class AuditLog(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='audit_logs',
        db_column='user_id',
    )
    action = models.CharField(max_length=100)
    table_name = models.CharField(max_length=50, blank=True, null=True)
    record_id = models.IntegerField(blank=True, null=True)
    details = models.TextField(blank=True, null=True)
    ip_address = models.CharField(max_length=50, blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'audit_logs'
        managed = False


class Notification(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        'core.User',
        on_delete=models.CASCADE,
        related_name='notifications',
        db_column='user_id',
    )
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.SET_NULL,
        related_name='notifications',
        db_column='group_id',
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=100)
    message = models.TextField()
    type = models.CharField(max_length=30, blank=True, null=True)
    is_read = models.BooleanField(blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'notifications'
        managed = False


class Report(models.Model):
    id = models.AutoField(primary_key=True)
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.PROTECT,
        related_name='reports',
        db_column='group_id',
    )
    title = models.CharField(max_length=100)
    type = models.CharField(max_length=30)
    file_url = models.CharField(max_length=500, blank=True, null=True)
    generated_by = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='generated_reports',
        db_column='generated_by',
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'reports'
        managed = False
