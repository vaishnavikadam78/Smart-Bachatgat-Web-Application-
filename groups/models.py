from django.db import models
from django.db.models.functions import Now

from core.models import TimestampWithoutTimeZoneField


class Gallery(models.Model):
    id = models.AutoField(primary_key=True)
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.CASCADE,
        related_name='gallery_items',
        db_column='group_id',
    )
    meeting = models.ForeignKey(
        'groups.Meeting',
        on_delete=models.SET_NULL,
        related_name='gallery_items',
        db_column='meeting_id',
        blank=True,
        null=True,
    )
    image_url = models.CharField(max_length=500)
    caption = models.CharField(max_length=200, blank=True, null=True)
    uploaded_by = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='uploaded_gallery_items',
        db_column='uploaded_by',
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'gallery'
        managed = False


class InviteCode(models.Model):
    id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=20, unique=True)
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.CASCADE,
        related_name='invite_codes',
        db_column='group_id',
        blank=True,
        null=True,
    )
    leader = models.ForeignKey(
        'core.User',
        on_delete=models.CASCADE,
        related_name='invite_codes',
        db_column='leader_id',
        blank=True,
        null=True,
    )
    expires_at = TimestampWithoutTimeZoneField()
    max_uses = models.IntegerField(blank=True, null=True, db_default=10)
    used_count = models.IntegerField(blank=True, null=True, db_default=0)
    is_active = models.BooleanField(blank=True, null=True, db_default=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'invite_codes'
        managed = False


class Meeting(models.Model):
    id = models.AutoField(primary_key=True)
    group = models.ForeignKey(
        'core.Group',
        on_delete=models.SET_NULL,
        related_name='meetings',
        db_column='group_id',
        blank=True,
        null=True,
    )
    title = models.CharField(max_length=100)
    agenda = models.TextField(blank=True, null=True)
    date = models.DateField()
    time = models.CharField(max_length=20, blank=True, null=True)
    venue = models.CharField(max_length=200, blank=True, null=True)
    attendance = models.IntegerField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    scheduled_by = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='scheduled_meetings',
        db_column='scheduled_by',
    )
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'meetings'
        managed = False


class Scheme(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    benefits = models.TextField(blank=True, null=True)
    eligibility = models.TextField(blank=True, null=True)
    documents = models.TextField(blank=True, null=True)
    last_date = models.DateField(blank=True, null=True)
    process = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'schemes'
        managed = False


class SchemeApplication(models.Model):
    id = models.AutoField(primary_key=True)
    scheme = models.ForeignKey(
        'groups.Scheme',
        on_delete=models.PROTECT,
        related_name='applications',
        db_column='scheme_id',
    )
    member = models.ForeignKey(
        'core.Member',
        on_delete=models.PROTECT,
        related_name='scheme_applications',
        db_column='member_id',
    )
    user = models.ForeignKey(
        'core.User',
        on_delete=models.PROTECT,
        related_name='scheme_applications',
        db_column='user_id',
    )
    status = models.CharField(max_length=20, blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    applied_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())
    updated_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())

    class Meta:
        db_table = 'scheme_applications'
        managed = False
