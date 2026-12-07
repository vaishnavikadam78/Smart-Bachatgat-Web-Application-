import os
import re
from datetime import date, datetime, time, timedelta

from django.db import transaction
from django.db.models import Q
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import validate_payload
from core.models import Group, Member, User
from finance.models import Loan
from groups.models import Meeting
from .models import Notification
from .serializers import GroupReminderPayloadSerializer
from core.utils import _send_email


NOTIFICATION_MODE = os.environ.get('NOTIFICATION_MODE', 'PRODUCTION').strip().upper()
if NOTIFICATION_MODE not in ('PRODUCTION', 'DEMO'):
    NOTIFICATION_MODE = 'PRODUCTION'


def _integer_setting(name, default):
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


PRODUCTION_NOTIFICATION_WINDOW_DAYS = _integer_setting(
    'PRODUCTION_NOTIFICATION_WINDOW_DAYS',
    2,
)
DEMO_NOTIFICATION_WINDOW_MINUTES = _integer_setting(
    'DEMO_NOTIFICATION_WINDOW_MINUTES',
    10,
)


def get_notification_window():
    if NOTIFICATION_MODE == 'DEMO':
        return timedelta(minutes=DEMO_NOTIFICATION_WINDOW_MINUTES)
    return timedelta(days=PRODUCTION_NOTIFICATION_WINDOW_DAYS)


def parse_due_time_from_notes(notes):
    if not notes:
        return None
    match = re.search(r'due_time\s*[:=]\s*([0-2]?\d:[0-5]\d)', notes)
    if not match:
        return None
    hour, minute = map(int, match.group(1).split(':'))
    if 0 <= hour < 24 and 0 <= minute < 60:
        return time(hour, minute)
    return None


def get_loan_due_datetime(loan):
    if not loan.due_date:
        return None
    due_time = parse_due_time_from_notes(loan.notes) or time(17, 0)
    return datetime.combine(loan.due_date, due_time)


def format_notification_email(title, message):
    return f'''
    <div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden">
      <div style="background:linear-gradient(135deg,#3b82f6,#8b5cf6);padding:22px;color:white;text-align:center">
        <h2 style="margin:0;font-size:20px">Smart Bachatgat Notification</h2>
      </div>
      <div style="padding:24px;background:white;color:#111827">
        <h3 style="margin:0 0 12px;font-size:18px;color:#0f172a">{title}</h3>
        <p style="margin:0;color:#475569;line-height:1.7">{message}</p>
      </div>
      <div style="padding:14px 24px;background:#f8fafc;color:#64748b;font-size:12px;">
        This is an automated alert from Smart Bachatgat.
      </div>
    </div>
    '''


def _queue_email(email, subject, title, message):
    html = format_notification_email(title, message)
    transaction.on_commit(
        lambda: _send_email(email, subject, message, html_body=html),
        robust=True,
    )


def create_notification(
    user_id,
    title,
    message,
    notif_type='info',
    group_id=None,
    email=None,
):
    with transaction.atomic():
        notification = Notification.objects.create(
            user_id=user_id,
            group_id=group_id,
            title=title,
            message=message,
            type=notif_type,
        )
        if email:
            _queue_email(
                email,
                f'Smart Bachatgat — {title}',
                title,
                message,
            )
    return notification


def notify_group(group_id, title, message, notif_type='info'):
    with transaction.atomic():
        users = User.objects.filter(group_id=group_id, is_active=True)
        for user in users:
            create_notification(
                user.id,
                title,
                message,
                notif_type,
                group_id=group_id,
                email=user.email,
            )


def notify_all_groups(title, message, notif_type='info'):
    with transaction.atomic():
        users = User.objects.filter(is_active=True)
        for user in users:
            create_notification(
                user.id,
                title,
                message,
                notif_type,
                group_id=None,
                email=user.email,
            )


def reminder_already_sent(title, group_id, within_days=4):
    cutoff = datetime.utcnow() - timedelta(days=within_days)
    notification_group_id = None if group_id == 0 else group_id
    return Notification.objects.filter(
        title=title,
        group_id=notification_group_id,
        created_at__gte=cutoff,
    ).exists()


def send_meeting_reminders():
    with transaction.atomic():
        today = date.today()
        in_two_days = today + timedelta(days=2)
        sent_count = 0
        meetings = Meeting.objects.select_for_update().filter(
            date__range=(today, in_two_days),
        )
        for meeting in meetings:
            title = f'📅 Meeting Reminder: {meeting.title}'
            message = f'Your meeting is scheduled for {meeting.date}.'
            if meeting.time:
                message += f' Time: {meeting.time}.'
            if meeting.venue:
                message += f' Venue: {meeting.venue}.'
            message += ' Please attend on time.'
            if reminder_already_sent(title, meeting.group_id or 0):
                continue
            if meeting.group_id == 0:
                notify_all_groups(title, message, 'meeting')
            else:
                notify_group(meeting.group_id, title, message, 'meeting')
            sent_count += 1
    return sent_count


def _member_for_loan(loan):
    return Member.objects.filter(pk=loan.member_id).first()


def send_loan_due_reminders():
    with transaction.atomic():
        today = date.today()
        window = get_notification_window()
        if NOTIFICATION_MODE == 'DEMO':
            candidate_end = today + timedelta(days=1)
        else:
            candidate_end = today + window

        loans = Loan.objects.select_for_update().filter(
            status='Active',
            balance__gt=0,
            due_date__range=(today, candidate_end),
        )
        if NOTIFICATION_MODE == 'DEMO':
            now = datetime.utcnow()
            loans = [
                loan for loan in loans
                if get_loan_due_datetime(loan) is not None
                and 0 <= (get_loan_due_datetime(loan) - now).total_seconds()
                <= window.total_seconds()
            ]

        sent_count = 0
        for loan in loans:
            member = _member_for_loan(loan)
            if member is None:
                continue

            due_datetime = get_loan_due_datetime(loan)
            time_text = f' at {due_datetime.strftime("%H:%M")}' if due_datetime else ''
            if NOTIFICATION_MODE == 'DEMO':
                message = (
                    f'Your loan installment of ₹{loan.balance:,.0f} is due within the next '
                    f'{int(window.total_seconds() // 60)} minutes on {loan.due_date}{time_text}.'
                )
            else:
                message = (
                    f'Your loan installment of ₹{loan.balance:,.0f} is due on '
                    f'{loan.due_date}{time_text}.'
                )
            if loan.notes:
                message += f' Notes: {loan.notes}.'
            title = f'⚠️ EMI Due Reminder: {loan.loan_id}'
            if reminder_already_sent(title, loan.group_id):
                continue

            user = User.objects.filter(
                member_id=member.member_id,
                group_id=member.group_id,
            ).first()
            if user:
                create_notification(
                    user.id,
                    title,
                    message,
                    'warning',
                    group_id=loan.group_id,
                    email=user.email,
                )
                sent_count += 1
                if user.email:
                    _queue_loan_due_email(user, loan, time_text)

            group = Group.objects.filter(pk=loan.group_id).first()
            if group and group.leader_id:
                leader = User.objects.filter(pk=group.leader_id).first()
                if leader:
                    leader_title = f'⚠️ Loan Due Alert: {loan.loan_id}'
                    leader_message = (
                        f'Member {member.name} has a loan due on '
                        f'{loan.due_date}{time_text}.'
                    )
                    create_notification(
                        leader.id,
                        leader_title,
                        leader_message,
                        'warning',
                        group_id=loan.group_id,
                        email=leader.email,
                    )
                    sent_count += 1
    return sent_count


def _queue_loan_due_email(user, loan, time_text):
    due_date = f'{loan.due_date}{time_text}'
    body = (
        f'<p>Hello {user.name},</p><p>Your loan EMI is due.</p>'
        f'<p>Loan ID: {loan.loan_id}<br>Amount: ₹ {loan.balance}<br>'
        f'Due Date: {due_date}</p>'
    )
    transaction.on_commit(
        lambda: _send_email(
            user.email,
            f'Loan Due Reminder — {loan.loan_id}',
            body,
            html_body=body,
        ),
        robust=True,
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def group_reminder(request):
    data, error = validate_payload(GroupReminderPayloadSerializer, request.data)
    if error:
        return error
    if request.user.role == 'leader' and request.user.group_id != data['group_id']:
        raise PermissionDenied('Cannot send reminders outside your group')
    if data['group_id'] == 0 and request.user.role != 'admin':
        raise PermissionDenied('Only admin can broadcast to all groups')

    if data['group_id'] == 0:
        notify_all_groups(data['title'], data['message'], 'info')
    else:
        notify_group(data['group_id'], data['title'], data['message'], 'info')
    return Response({'ok': True, 'message': 'Reminder sent'})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def run_scheduler(request):
    if request.user.role != 'admin':
        raise PermissionDenied('Access denied. Required role: admin')
    with transaction.atomic():
        meeting_count = send_meeting_reminders()
        loan_count = send_loan_due_reminders()
    return Response({
        'ok': True,
        'mode': NOTIFICATION_MODE,
        'meetings_sent': meeting_count,
        'loan_reminders_sent': loan_count,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_notification_mode(request):
    return Response({
        'mode': NOTIFICATION_MODE,
        'production_window_days': PRODUCTION_NOTIFICATION_WINDOW_DAYS,
        'demo_window_minutes': DEMO_NOTIFICATION_WINDOW_MINUTES,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_my_notifications(request):
    notifications = Notification.objects.filter(
        user_id=request.user.id,
    ).order_by('-created_at').values()[:50]
    return Response(list(notifications))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def unread_count(request):
    count = Notification.objects.filter(
        user_id=request.user.id,
        is_read=False,
    ).count()
    return Response({'count': count})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def mark_read(request, notif_id):
    with transaction.atomic():
        notification = Notification.objects.select_for_update().filter(pk=notif_id).first()
        if notification:
            notification.is_read = True
            notification.save(update_fields=['is_read'])
    return Response({'ok': True})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def mark_all_read(request):
    with transaction.atomic():
        unread = Notification.objects.select_for_update().filter(
            user_id=request.user.id,
            is_read=False,
        )
        unread.update(is_read=True)
    return Response({'ok': True})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def check_meeting_alerts(request):
    today = date.today()
    in_two_days = today + timedelta(days=2)
    group_id = request.user.group_id or 0
    meetings = Meeting.objects.filter(
        date__range=(today, in_two_days),
    ).filter(
        Q(group_id=group_id) | Q(group_id=0) | Q(group__isnull=True)
    )
    alerts = [{
        'id': meeting.id,
        'title': meeting.title,
        'date': str(meeting.date),
        'time': meeting.time,
        'venue': meeting.venue,
    } for meeting in meetings]
    return Response({'alerts': alerts, 'count': len(alerts)})
