from datetime import date, datetime

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import validate_payload
from core.models import Group, Member, User
from core.passwords import hash_password
from core.utils import _send_email, find_member_for_user
from operations.models import Notification
from .serializers import MemberPayloadSerializer


MAX_MEMBERS = 12


def _member_id(name, group):
    first_name = name.split()[0].lower()[:6]
    if group and group.group_id and group.group_id.upper().startswith('GRP'):
        try:
            index = int(group.group_id[3:])
            if 1 <= index <= 26:
                suffix = chr(ord('A') + index - 1)
                return _unique_member_id(f'{first_name}_mb{suffix}')
        except ValueError:
            pass
    if group and group.name:
        group_suffix = group.name.strip()[-1:].upper()
        if group_suffix.isalpha():
            return _unique_member_id(f'{first_name}_mb{group_suffix}')
    return _unique_member_id(f'{first_name}_mbA')


def _unique_member_id(base):
    candidate = base[:10]
    index = 1
    while Member.objects.filter(member_id=candidate).exists():
        number = str(index)
        candidate = f'{base[:10 - len(number)]}{number}'
        index += 1
    return candidate


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_members(request, group_id):
    if request.user.role == 'leader' and request.user.group_id and request.user.group_id != group_id:
        return Response([])
    members = Member.objects.filter(group_id=group_id, status='Active').values()
    return Response(list(members))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_group_members(request):
    if not request.user.group_id:
        return Response([])
    members = Member.objects.filter(
        group_id=request.user.group_id,
        status='Active',
    ).values()
    return Response(list(members))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_members(request):
    members = Member.objects.filter(status='Active')
    if request.user.role == 'leader':
        if not request.user.group_id:
            return Response([])
        members = members.filter(group_id=request.user.group_id)
    return Response(list(members.values()))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_member(request):
    data, error = validate_payload(MemberPayloadSerializer, request.data)
    if error:
        return error

    try:
        with transaction.atomic():
            if request.user.role == 'leader':
                group_id = request.user.group_id
                if not group_id:
                    return Response(
                        {'detail': 'You are not assigned to any group. Contact admin.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            else:
                group_id = data.get('group_id') or request.user.group_id
                if not group_id:
                    first_group = Group.objects.order_by('id').first()
                    group_id = first_group.id if first_group else None
                if not group_id:
                    return Response({'detail': 'No group found'}, status=status.HTTP_400_BAD_REQUEST)

            group = Group.objects.select_for_update().filter(pk=group_id).first()
            if group is None:
                raise NotFound('Group not found')
            if group.leader_id is None and request.user.role != 'admin':
                raise PermissionDenied('Cannot add member to a group without a leader.')

            active_count = Member.objects.filter(
                group_id=group_id,
                status='Active',
            ).count()
            if active_count >= MAX_MEMBERS:
                return Response(
                    {'detail': f'Group is full! Maximum {MAX_MEMBERS} members allowed.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if Member.objects.filter(
                phone=data['phone'],
                status='Active',
            ).exists():
                return Response(
                    {'detail': 'A member with this phone already exists.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if data.get('email') and User.objects.filter(email=data['email']).exists():
                return Response(
                    {
                        'detail': (
                            f'Email {data["email"]} is already in use. '
                            'Please use a different email.'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            member_id = _member_id(data['name'], group)
            username = member_id.lower()
            password = f'Member@{member_id}'
            if User.objects.filter(username=username).exists():
                return Response(
                    {'detail': f'Username {username} already exists'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            member = Member.objects.create(
                member_id=member_id,
                group=group,
                leader_id=group.leader_id,
                name=data['name'],
                phone=data['phone'],
                email=data.get('email') or None,
                address=data.get('address') or None,
                aadhar_no=data.get('aadhar_no') or None,
                occupation=data.get('occupation') or None,
                total_savings=0.0,
                total_loans=0.0,
                meetings_att=0,
                join_date=date.today(),
                status='Active',
            )
            new_user = User.objects.create(
                name=data['name'],
                username=username,
                email=data.get('email') or None,
                phone=data['phone'],
                password=hash_password(password),
                role='member',
                group=group,
                member_id=member_id,
                is_active=True,
                email_verified=True,
                created_at=datetime.utcnow(),
            )

            if group.leader_id:
                Notification.objects.create(
                    user_id=group.leader_id,
                    group=group,
                    title='👤 New Member Added',
                    message=f'{data["name"]} has been added to {group.name}. Member ID: {member_id}',
                    type='info',
                    is_read=False,
                )

            if data.get('email'):
                Notification.objects.create(
                    user=new_user,
                    group=group,
                    title='🎉 Welcome to your group!',
                    message=(
                        f'Your member account has been created. Username: {username}. '
                        'You can login now!'
                    ),
                    type='success',
                    is_read=False,
                )
                email_body = (
                    f'<p>Hello {data["name"]},</p>'
                    '<p>Your Smart Bachatgat member account is ready.</p>'
                    f'<p>Username: <strong>{username}</strong></p>'
                    f'<p>Password: <strong>{password}</strong></p>'
                    '<p>Your email has been verified. You can login immediately.</p>'
                )
                transaction.on_commit(
                    lambda: _send_email(
                        data['email'],
                        'Your Smart Bachatgat Member Account Ready',
                        email_body,
                    ),
                    robust=True,
                )

            member_data = Member.objects.filter(pk=member.pk).values().get()
    except IntegrityError:
        return Response(
            {'detail': 'Member could not be created because the username, email, or member ID already exists.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response({
        'member': member_data,
        'username': new_user.username,
        'password': password,
        'member_id': new_user.member_id,
    }, status=status.HTTP_201_CREATED)


def get_member(request, member_id):
    member = Member.objects.filter(pk=member_id).values().first()
    if member is None:
        raise NotFound('Member not found')
    if request.user.role == 'leader' and member['group_id'] != request.user.group_id:
        raise PermissionDenied('Access denied')
    return Response(member)


def remove_member(request, member_id):
    with transaction.atomic():
        member = Member.objects.select_for_update().filter(pk=member_id).first()
        if member is None:
            raise NotFound('Member not found')
        if request.user.role == 'leader' and member.group_id != request.user.group_id:
            raise PermissionDenied('Cannot remove member from another group')
        member.status = 'Inactive'
        member.save(update_fields=['status'])
    return Response({'message': 'Member removed'})


@api_view(['GET', 'DELETE'])
@permission_classes([IsAuthenticated])
def member_detail(request, member_id):
    if request.method == 'GET':
        return get_member(request, member_id)
    return remove_member(request, member_id)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def approve_member(request, username):
    with transaction.atomic():
        user = User.objects.select_for_update().filter(username=username).first()
        if user is None:
            raise NotFound('User not found')
        user.is_active = True
        user.save(update_fields=['is_active'])
    return Response({'message': f"Member '{username}' approved"})
