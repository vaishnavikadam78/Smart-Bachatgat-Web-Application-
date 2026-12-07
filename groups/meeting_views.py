from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role, validate_payload
from core.models import Group, User
from operations.models import Notification
from .models import Meeting
from .serializers import AttendancePayloadSerializer, MeetingPayloadSerializer
from core.utils import _send_email


def _meeting_notification_recipients(group_id):
    users = User.objects.filter(is_active=True)
    if group_id not in (None, 0):
        users = users.filter(group_id=group_id)
    return list(users)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_meetings(request, group_id):
    if (
        request.user.role in ('leader', 'member')
        and request.user.group_id != group_id
    ):
        return Response([])
    meetings = Meeting.objects.filter(
        Q(group_id=group_id) | Q(group__isnull=True) | Q(group_id=0),
    ).order_by('date').values()
    return Response(list(meetings))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_meetings(request):
    require_role(request, 'admin')
    return Response(list(Meeting.objects.order_by('date').values()))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def upcoming_alerts(request):
    today = date.today()
    in_two_days = today + timedelta(days=2)
    group_id = request.user.group_id or 0
    meetings = Meeting.objects.filter(
        date__range=(today, in_two_days),
    ).filter(
        Q(group_id=group_id) | Q(group__isnull=True) | Q(group_id=0),
    )
    return Response(list(meetings.values()))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_meeting(request):
    data, error = validate_payload(MeetingPayloadSerializer, request.data)
    if error:
        return error
    require_role(request, 'admin', 'leader')

    if request.user.role == 'admin':
        target_group_id = data.get('group_id') or None
    else:
        target_group_id = request.user.group_id or data.get('group_id')
        if target_group_id in (None, 0):
            return Response(
                {'detail': 'You are not assigned to a group.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

    try:
        with transaction.atomic():
            if target_group_id not in (None, 0):
                group_exists = Group.objects.filter(pk=target_group_id).exists()
                if not group_exists:
                    raise NotFound('Group not found')
            meeting = Meeting.objects.create(
                group_id=target_group_id,
                title=data['title'],
                agenda=data.get('agenda'),
                date=data['date'],
                time=data.get('time'),
                venue=data.get('venue'),
                scheduled_by_id=request.user.id,
            )

            title = f'📅 Meeting Scheduled: {data["title"]}'
            message = f'A meeting has been scheduled for {data["date"]}'
            if data.get('time'):
                message += f' at {data["time"]}'
            if data.get('venue'):
                message += f' at {data["venue"]}'
            if data.get('agenda'):
                message += f'. Agenda: {data["agenda"]}'

            recipients = _meeting_notification_recipients(target_group_id)
            Notification.objects.bulk_create([
                Notification(
                    user_id=user.id,
                    group_id=target_group_id if target_group_id not in (None, 0) else None,
                    title=title,
                    message=message,
                    type='meeting',
                    is_read=False,
                )
                for user in recipients
            ])
            for user in recipients:
                if user.email:
                    transaction.on_commit(
                        lambda user_email=user.email: _send_email(
                            user_email,
                            f'Smart Bachatgat — {title}',
                            message,
                        ),
                        robust=True,
                    )
            result = Meeting.objects.filter(pk=meeting.pk).values().get()
    except IntegrityError:
        return Response(
            {'detail': 'Meeting could not be saved because a related record was not found.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(['PUT'])
@permission_classes([IsAuthenticated])
def update_attendance(request, meeting_id):
    data, error = validate_payload(
        AttendancePayloadSerializer,
        request.query_params,
        location='query',
    )
    if error:
        return error
    require_role(request, 'admin', 'leader')

    with transaction.atomic():
        meeting = Meeting.objects.select_for_update().filter(pk=meeting_id).first()
        if meeting is None:
            raise NotFound('Meeting not found')
        if request.user.role == 'leader' and meeting.group_id != request.user.group_id:
            raise PermissionDenied("Cannot update attendance for another group's meeting")
        meeting.attendance = data['attendance']
        if data.get('notes'):
            meeting.notes = data['notes']
        meeting.save(update_fields=['attendance', 'notes'])
        result = Meeting.objects.filter(pk=meeting.pk).values().get()
    return Response(result)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_meeting(request, meeting_id):
    require_role(request, 'admin', 'leader')
    with transaction.atomic():
        meeting = Meeting.objects.select_for_update().filter(pk=meeting_id).first()
        if meeting is None:
            raise NotFound('Meeting not found')
        if request.user.role == 'leader' and meeting.group_id != request.user.group_id:
            raise PermissionDenied("Cannot delete another group's meeting")
        meeting.delete()
    return Response({'message': 'Meeting deleted'})
