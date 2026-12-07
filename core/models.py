from django.db import models
from django.db.models.functions import Now


class RoleEnumField(models.CharField):
    def db_type(self, connection):
        if connection.vendor == 'postgresql':
            return 'roleenum'
        return super().db_type(connection)


class TimestampWithoutTimeZoneField(models.DateTimeField):
    def db_type(self, connection):
        if connection.vendor == 'postgresql':
            return 'timestamp without time zone'
        return super().db_type(connection)


class Group(models.Model):
    id = models.AutoField(primary_key=True)
    group_id = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=100)
    leader = models.ForeignKey(
        'User',
        on_delete=models.PROTECT,
        related_name='led_groups',
        db_column='leader_id',
        blank=True,
        null=True,
    )
    opening_date = models.DateField()
    meeting_day = models.CharField(max_length=20, blank=True, null=True)
    location = models.CharField(max_length=200, blank=True, null=True)
    total_savings = models.FloatField(blank=True, null=True)
    status = models.CharField(max_length=20, blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())
    created_by = models.IntegerField(blank=True, null=True)

    class Meta:
        db_table = 'groups'
        managed = False


class Member(models.Model):
    id = models.AutoField(primary_key=True)
    member_id = models.CharField(max_length=10, unique=True)
    group = models.ForeignKey(
        'Group',
        on_delete=models.PROTECT,
        related_name='members',
        db_column='group_id',
    )
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    email = models.CharField(max_length=100, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    aadhar_no = models.CharField(max_length=20, blank=True, null=True)
    occupation = models.CharField(max_length=100, blank=True, null=True)
    total_savings = models.FloatField(blank=True, null=True)
    total_loans = models.FloatField(blank=True, null=True)
    meetings_att = models.IntegerField(blank=True, null=True)
    join_date = models.DateField()
    status = models.CharField(max_length=20, blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())
    leader_id = models.IntegerField(blank=True, null=True)

    class Meta:
        db_table = 'members'
        managed = False


class User(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    username = models.CharField(max_length=50, unique=True)
    email = models.CharField(max_length=100, unique=True, blank=True, null=True)
    password = models.CharField(max_length=255)
    role = RoleEnumField(
        max_length=6,
        choices=(
            ('admin', 'admin'),
            ('leader', 'leader'),
            ('member', 'member'),
        ),
    )
    phone = models.CharField(max_length=15, blank=True, null=True)
    group = models.ForeignKey(
        'Group',
        on_delete=models.SET_NULL,
        related_name='user_accounts',
        db_column='group_id',
        blank=True,
        null=True,
    )
    member_id = models.CharField(max_length=10, blank=True, null=True)
    is_active = models.BooleanField(blank=True, null=True)
    created_at = TimestampWithoutTimeZoneField(blank=True, null=True, db_default=Now())
    leader_id = models.CharField(max_length=10, blank=True, null=True)
    email_verified = models.BooleanField(blank=True, null=True, db_default=False)

    class Meta:
        db_table = 'users'
        managed = False

    @property
    def is_authenticated(self):
        return True

    @property
    def is_anonymous(self):
        return False
