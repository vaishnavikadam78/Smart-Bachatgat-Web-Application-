from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from datetime import date
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated, NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role, validate_payload
from core.models import Group, Member
from .serializers import GroupPayloadSerializer


MAX_MEMBERS_PER_GROUP = 12


def _member_count(queryset):
    return queryset.annotate(
        member_count=Count('members', filter=Q(members__status='Active')),
    )



@api_view(['GET'])
@permission_classes([IsAuthenticated])
def available_groups_for_leader(request):
    require_role(request, 'admin')
    groups = _member_count(
        Group.objects.filter(leader__isnull=True, status='Active')
    )
    return Response([{
        'id': group.id,
        'group_id': group.group_id,
        'name': group.name,
        'member_count': group.member_count,
        'max_members': MAX_MEMBERS_PER_GROUP,
        'slots_left': MAX_MEMBERS_PER_GROUP - group.member_count,
    } for group in groups])


def get_all_groups(request):
    groups = _member_count(
        Group.objects.filter(created_by__isnull=False, status='Active').select_related('leader')
    )
    return Response([{
        'id': group.id,
        'group_id': group.group_id,
        'name': group.name,
        'leader_id': group.leader_id,
        'leader_name': group.leader.name if group.leader_id else '—',
        'opening_date': str(group.opening_date) if group.opening_date else None,
        'meeting_day': group.meeting_day,
        'location': group.location,
        'total_savings': group.total_savings or 0,
        'status': group.status or 'Active',
        'member_count': group.member_count,
        'max_members': MAX_MEMBERS_PER_GROUP,
        'slots_left': MAX_MEMBERS_PER_GROUP - group.member_count,
    } for group in groups])


def create_group(request):
    data, error = validate_payload(GroupPayloadSerializer, request.data)
    if error:
        return error
    require_role(request, 'admin')

    try:
        with transaction.atomic():
            count = Group.objects.count()
            group_id = f'GRP{count + 1:03d}'
            while Group.objects.filter(group_id=group_id).exists():
                count += 1
                group_id = f'GRP{count + 1:03d}'

            group = Group.objects.create(
                name=data['name'],
                group_id=group_id,
                leader_id=None,
                created_by=request.user.id,
                opening_date=date.today(),
                meeting_day=data.get('meeting_day') or None,
                location=data.get('location') or None,
                total_savings=0.0,
                status='Active',
            )
    except IntegrityError:
        return Response(
            {'detail': 'Group could not be created because its generated ID already exists.'},
            status=status.HTTP_409_CONFLICT,
        )

    return Response({
        'id': group.id,
        'group_id': group.group_id,
        'name': group.name,
        'leader_id': group.leader_id,
        'opening_date': str(group.opening_date),
        'meeting_day': group.meeting_day,
        'location': group.location,
        'total_savings': 0,
        'status': group.status,
        'member_count': 0,
        'max_members': MAX_MEMBERS_PER_GROUP,
        'slots_left': MAX_MEMBERS_PER_GROUP,
    }, status=status.HTTP_201_CREATED)


def get_group(request, group_id):
    group = Group.objects.select_related('leader').filter(pk=group_id).first()
    if group is None:
        raise NotFound('Group not found')
    member_count = Member.objects.filter(group_id=group.id, status='Active').count()
    return Response({
        'id': group.id,
        'group_id': group.group_id,
        'name': group.name,
        'leader_id': group.leader_id,
        'leader_name': group.leader.name if group.leader_id else None,
        'opening_date': str(group.opening_date) if group.opening_date else None,
        'meeting_day': group.meeting_day,
        'location': group.location,
        'total_savings': group.total_savings or 0,
        'status': group.status or 'Active',
        'member_count': member_count,
    })


def update_group(request, group_id):
    data, error = validate_payload(GroupPayloadSerializer, request.data)
    if error:
        return error
    require_role(request, 'admin')
    with transaction.atomic():
        group = Group.objects.select_for_update().filter(pk=group_id).first()
        if group is None:
            raise NotFound('Group not found')
        group.name = data['name']
        group.meeting_day = data.get('meeting_day') or group.meeting_day
        group.location = data.get('location') or group.location
        group.save(update_fields=['name', 'meeting_day', 'location'])
        result = Group.objects.filter(pk=group.pk).values().get()
    return Response(result)


def delete_group(request, group_id):
    require_role(request, 'admin')
    with transaction.atomic():
        group = Group.objects.select_for_update().filter(pk=group_id).first()
        if group is None:
            raise NotFound('Group not found')
        group.status = 'Inactive'
        group.save(update_fields=['status'])
    return Response({'message': 'Group deactivated'})


@api_view(['GET', 'POST'])
def groups_collection(request):
    if request.method == 'GET':
        return get_all_groups(request)
    if not request.user.is_authenticated:
        raise NotAuthenticated('Not logged in. Please login first.')
    return create_group(request)


@api_view(['GET', 'PUT', 'DELETE'])
@permission_classes([IsAuthenticated])
def group_detail(request, group_id):
    if request.method == 'GET':
        return get_group(request, group_id)
    if request.method == 'PUT':
        return update_group(request, group_id)
    return delete_group(request, group_id)
