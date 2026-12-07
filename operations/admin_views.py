from django.db import DatabaseError, connection, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import AuthToken
from core.models import Group, Member, User
from finance.models import Deposit, Loan, Payment, Repayment
from groups.models import Meeting, SchemeApplication
from .models import Notification


def _require_admin(request):
    if request.user.role != 'admin':
        raise PermissionDenied('Access denied. Required role: admin')


def _reset_tables(statements, message, deleted):
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                for sql, params in statements:
                    cursor.execute(sql, params)
    except DatabaseError as exc:
        return Response(
            {'detail': f'Reset failed: {exc}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return Response({'message': message, 'deleted': deleted})


def _delete_table(table_name):
    return f'DELETE FROM {connection.ops.quote_name(table_name)}', ()


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reset_all_data(request):
    _require_admin(request)
    statements = [
        _delete_table('notifications'),
        _delete_table('auth_tokens'),
        _delete_table('payments'),
        _delete_table('repayments'),
        _delete_table('loans'),
        _delete_table('deposits'),
        _delete_table('scheme_applications'),
        _delete_table('members'),
        _delete_table('meetings'),
        _delete_table('groups'),
        (
            f'DELETE FROM {connection.ops.quote_name("users")} WHERE username <> %s',
            ('vaishnavi',),
        ),
    ]
    return _reset_tables(
        statements,
        'All data reset successfully',
        'users (except vaishnavi), groups, members, loans, deposits, payments, notifications, tokens',
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reset_member_data(request):
    _require_admin(request)
    return _reset_tables(
        [
            _delete_table('repayments'),
            _delete_table('loans'),
            _delete_table('deposits'),
            _delete_table('scheme_applications'),
            _delete_table('members'),
        ],
        'Member data reset successfully',
        'members, loans, deposits, scheme applications',
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reset_loans(request):
    _require_admin(request)
    return _reset_tables(
        [_delete_table('repayments'), _delete_table('loans')],
        'Loan data reset successfully',
        'loans, repayments',
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def reset_transactions(request):
    _require_admin(request)
    return _reset_tables(
        [_delete_table('deposits')],
        'Transaction data reset successfully',
        'deposits',
    )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_admin_stats(request):
    _require_admin(request)
    return Response({
        'groups': Group.objects.count(),
        'members': Member.objects.count(),
        'users': User.objects.count(),
        'leaders': User.objects.filter(role='leader').count(),
        'loans': Loan.objects.count(),
        'deposits': Deposit.objects.count(),
        'repayments': Repayment.objects.count(),
        'meetings': Meeting.objects.count(),
        'notifications': Notification.objects.count(),
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_members_with_leader(request):
    _require_admin(request)
    groups = {group.id: group for group in Group.objects.all()}
    leaders = {user.id: user for user in User.objects.all()}
    members = Member.objects.all()
    result = []
    for member in members:
        group = groups.get(member.group_id)
        leader = leaders.get(member.leader_id) if member.leader_id else None
        result.append({
            'id': member.id,
            'member_id': member.member_id,
            'name': member.name,
            'phone': member.phone,
            'email': member.email,
            'group_id': member.group_id,
            'group_name': group.name if group else 'N/A',
            'group_suffix': group.group_id if group else 'N/A',
            'leader_id': member.leader_id,
            'leader_name': leader.name if leader else 'N/A',
            'leader_code': leader.leader_id if leader else 'N/A',
            'status': member.status,
            'join_date': str(member.join_date) if member.join_date else None,
            'total_savings': member.total_savings,
            'meetings_attended': member.meetings_att,
        })
    return Response(result)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_leaders_with_group(request):
    _require_admin(request)
    groups = {group.id: group for group in Group.objects.all()}
    leaders = User.objects.filter(role='leader')
    result = []
    for leader in leaders:
        group = groups.get(leader.group_id)
        result.append({
            'id': leader.id,
            'name': leader.name,
            'username': leader.username,
            'leader_id': leader.leader_id,
            'email': leader.email,
            'phone': leader.phone,
            'group_id': leader.group_id,
            'group_name': group.name if group else 'N/A',
            'group_suffix': group.group_id if group else 'N/A',
            'member_count': Member.objects.filter(
                leader_id=leader.id,
                status='Active',
            ).count(),
            'status': 'Active' if leader.is_active else 'Inactive',
        })
    return Response(result)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_all_groups_detailed(request):
    _require_admin(request)
    leaders = {user.id: user for user in User.objects.all()}
    groups = Group.objects.all()
    result = []
    for group in groups:
        leader = leaders.get(group.leader_id) if group.leader_id else None
        member_count = Member.objects.filter(
            group_id=group.id,
            status='Active',
        ).count()
        result.append({
            'id': group.id,
            'group_id': group.group_id,
            'name': group.name,
            'leader_id': group.leader_id,
            'leader_name': leader.name if leader else 'Unassigned',
            'leader_code': leader.leader_id if leader else 'N/A',
            'member_count': member_count,
            'max_members': 12,
            'slots_left': 12 - member_count,
            'meeting_day': group.meeting_day,
            'location': group.location,
            'opening_date': str(group.opening_date) if group.opening_date else None,
            'status': group.status,
        })
    return Response(result)
