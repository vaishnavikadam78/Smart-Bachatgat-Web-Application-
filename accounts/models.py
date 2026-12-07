from django.db import models
from django.db.models.functions import Now

from core.models import TimestampWithoutTimeZoneField


class AuthToken(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        'core.User',
        on_delete=models.CASCADE,
        related_name='auth_tokens',
        db_column='user_id',
    )
    email = models.CharField(max_length=100, blank=True, null=True)
    token = models.CharField(max_length=255, unique=True)
    otp = models.CharField(max_length=15, blank=True, null=True)
    type = models.CharField(max_length=30)
    is_used = models.BooleanField(blank=True, null=True)
    expires_at = TimestampWithoutTimeZoneField()
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'auth_tokens'
        managed = False
