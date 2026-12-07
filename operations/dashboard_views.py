from datetime import date

from django.db.models import Sum
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role
from core.models import Group, Member, User
from finance.loan_utils import mark_overdue_loans
from finance.models import Deposit, Loan


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_dashboard(request):
    require_role(request, 'admin')
    mark_overdue_loans()
    total_savings = Group.objects.aggregate(total=Sum('total_savings'))['total'] or 0
    total_loan_amount = Loan.objects.aggregate(total=Sum('amount'))['total'] or 0
    return Response({
        'total_groups': Group.objects.filter(status='Active').count(),
        'total_leaders': User.objects.filter(role='leader', is_active=True).count(),
        'total_members': Member.objects.filter(status='Active').count(),
        'total_savings': total_savings,
        'active_loans': Loan.objects.filter(status__in=('Active', 'Overdue')).count(),
        'overdue_loans': Loan.objects.filter(status='Overdue').count(),
        'total_loan_amount': total_loan_amount,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def leader_dashboard(request, group_id):
    require_role(request, 'leader', 'admin')
    if request.user.role == 'leader' and request.user.group_id != group_id:
        return Response({
            'total_members': 0,
            'total_savings': 0,
            'active_loans': 0,
            'overdue_loans': 0,
            'recent_deposits': [],
        })

    mark_overdue_loans()
    recent = Deposit.objects.filter(
        group_id=group_id,
    ).order_by('-date').values('id', 'member_id', 'amount', 'date')[:5]
    deposits = [{
        'id': deposit['id'],
        'member_id': deposit['member_id'],
        'amount': deposit['amount'],
        'date': str(deposit['date']),
    } for deposit in recent]
    savings = Deposit.objects.filter(group_id=group_id).aggregate(total=Sum('amount'))['total'] or 0
    return Response({
        'total_members': Member.objects.filter(
            group_id=group_id,
            status='Active',
        ).count(),
        'total_savings': savings,
        'active_loans': Loan.objects.filter(
            group_id=group_id,
            status__in=('Active', 'Overdue'),
        ).count(),
        'overdue_loans': Loan.objects.filter(
            group_id=group_id,
            status='Overdue',
        ).count(),
        'recent_deposits': deposits,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def member_dashboard(request):
    require_role(request, 'member')
    mark_overdue_loans()
    member = Member.objects.filter(member_id=request.user.member_id).first()
    if member is None:
        return Response({'message': 'Profile not found'})

    today = date.today()
    months_active = max((today - member.join_date).days // 30, 1)
    deposit_count = Deposit.objects.filter(member_id=member.id).count()
    credit_score = min(int((deposit_count / months_active) * 100), 100)
    active_loans = Loan.objects.filter(
        member_id=member.id,
        status='Active',
    ).values('loan_id', 'amount', 'balance', 'status')
    recent = Deposit.objects.filter(
        member_id=member.id,
    ).order_by('-date').values('amount', 'date', 'description')[:5]
    return Response({
        'name': member.name,
        'member_id': member.member_id,
        'total_savings': member.total_savings,
        'total_loans': member.total_loans,
        'meetings_att': member.meetings_att,
        'credit_score': credit_score,
        'active_loans': list(active_loans),
        'recent_deposits': [{
            'amount': deposit['amount'],
            'date': str(deposit['date']),
            'description': deposit['description'],
        } for deposit in recent],
    })
