import logging
import smtplib

from django.conf import settings
from django.core.mail import send_mail

from .models import Member


logger = logging.getLogger(__name__)


def _send_email(recipient, subject, body, html_body=None):
    try:
        sent = send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            [recipient],
            html_message=html_body,
            fail_silently=False,
        )
        if not sent:
            logger.warning('Email backend did not send message to %s (%s)', recipient, subject)
    except (OSError, smtplib.SMTPException):
        logger.exception('Could not send email to %s (%s)', recipient, subject)


def find_member_for_user(user, lock=False):
    members = Member.objects.select_for_update() if lock else Member.objects
    member = None
    if user.member_id:
        member = members.filter(member_id=user.member_id).first()
    if member is None:
        member = members.filter(name=user.name, group_id=user.group_id).first()
    return member
