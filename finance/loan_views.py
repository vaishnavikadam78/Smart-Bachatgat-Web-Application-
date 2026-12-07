import random
import string
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role, validate_payload
from .loan_utils import calculate_fine_amount, get_loan_details, get_overdue_summary, mark_overdue_loans
from core.models import Group, Member, User
from operations.models import Notification
from .models import Loan
from .serializers import (
    LoanApplyPayloadSerializer,
    LoanCreatePayloadSerializer,
    OptionalGroupQuerySerializer,
)
from core.utils import _send_email, find_member_for_user


def _new_loan_id():
    while True:
        candidate = 'L' + ''.join(random.choices(string.digits, k=4))
        if not Loan.objects.filter(loan_id=candidate).exists():
            return candidate


def _loan_values(loan):
    return Loan.objects.filter(pk=loan.pk).values().get()


def _get_group_loans(request, group_id):
    mark_overdue_loans()
    if request.user.role == 'leader' and request.user.group_id != group_id:
        return Response([])
    loans = Loan.objects.filter(group_id=group_id).order_by('-disbursed_date').values()
    return Response(list(loans))


def _list_loans(request):
    mark_overdue_loans()
    group_id_data, error = validate_payload(
        OptionalGroupQuerySerializer,
        request.query_params,
        location='query',
    )
    if error:
        return error

    loans = Loan.objects.all()
    if request.user.role == 'leader':
        loans = loans.filter(group_id=request.user.group_id)
    elif request.user.role == 'member':
        member = find_member_for_user(request.user)
        if member is None:
            return Response([])
        loans = loans.filter(member_id=member.id)
    if group_id_data.get('group_id'):
        loans = loans.filter(group_id=group_id_data['group_id'])
    return Response(list(loans.order_by('-disbursed_date').values()))


def _create_loan(request):
    data, error = validate_payload(LoanCreatePayloadSerializer, request.data)
    if error:
        return error
    if request.user.role == 'leader' and request.user.group_id != data['group_id']:
        raise PermissionDenied('Cannot create loan outside your group')

    due_date = data.get('due_date') or (date.today() + timedelta(days=180))
    try:
        with transaction.atomic():
            group = Group.objects.select_for_update().filter(pk=data['group_id']).first()
            if group is None:
                raise NotFound('Group not found')
            member = Member.objects.select_for_update().filter(pk=data['member_id']).first()
            if member is None:
                raise NotFound('Member not found')

            loan = Loan.objects.create(
                loan_id=_new_loan_id(),
                member=member,
                group=group,
                amount=data['amount'],
                interest_rate=data['interest_rate'],
                disbursed_date=data['disbursed_date'],
                due_date=due_date,
                amount_paid=0.0,
                balance=data['amount'],
                status='Active',
                approved_by_id=request.user.id,
            )
            member.total_loans = (member.total_loans or 0) + data['amount']
            member.save(update_fields=['total_loans'])
            result = _loan_values(loan)
    except IntegrityError:
        return Response(
            {'detail': 'Loan could not be created because a related record or loan ID already exists.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(result, status=status.HTTP_201_CREATED)


def _apply_loan(request):
    data, error = validate_payload(LoanApplyPayloadSerializer, request.data)
    if error:
        return error
    if request.user.role != 'member':
        raise PermissionDenied('Only members can apply for loans')

    try:
        with transaction.atomic():
            member = find_member_for_user(request.user, lock=True)
            if member is None:
                raise NotFound('Member profile not found. Ask your leader to add you first.')
            group = Group.objects.select_for_update().filter(pk=member.group_id).first()
            if group is None:
                raise NotFound('Group not found')

            active_loan = Loan.objects.select_for_update().filter(
                member_id=member.id,
                status__in=('Active', 'Pending'),
            ).first()
            if active_loan:
                return Response(
                    {'detail': 'You already have an active or pending loan.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            due_date = date.today() + timedelta(days=data['tenure_months'] * 30)
            notes = (
                f'Purpose: {data["purpose"]}. '
                f'Documents: {data.get("documents") or "Not specified"}. '
                f'{data.get("notes") or ""}'
            )
            loan = Loan.objects.create(
                loan_id=_new_loan_id(),
                member=member,
                group=group,
                amount=data['amount'],
                interest_rate=2.0,
                disbursed_date=date.today(),
                due_date=due_date,
                amount_paid=0.0,
                balance=data['amount'],
                status='Pending',
                approved_by=None,
                notes=notes,
            )
            member.total_loans = (member.total_loans or 0) + data['amount']
            member.save(update_fields=['total_loans'])
            if group.leader_id:
                Notification.objects.create(
                    user_id=group.leader_id,
                    group=group,
                    title=f'🏦 Loan Application: {member.name}',
                    message=(
                        f'{member.name} applied for ₹{data["amount"]:,.0f} loan. '
                        f'Purpose: {data["purpose"]}. Please review.'
                    ),
                    type='info',
                    is_read=False,
                )
    except IntegrityError:
        return Response(
            {'detail': 'Loan application could not be saved because a related record or loan ID already exists.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response({
        'loan_id': loan.loan_id,
        'status': 'Pending',
        'amount': data['amount'],
        'message': 'Application submitted! Awaiting leader approval.',
    }, status=status.HTTP_201_CREATED)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def loan_collection(request):
    if request.method == 'GET':
        return _list_loans(request)
    return _create_loan(request)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def loans_by_group(request, group_id):
    return _get_group_loans(request, group_id)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def apply_loan(request):
    return _apply_loan(request)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_loans(request):
    mark_overdue_loans()
    member = find_member_for_user(request.user)
    if member is None:
        return Response([])
    loans = Loan.objects.filter(member_id=member.id).order_by('-disbursed_date').values()
    return Response(list(loans))


def _change_loan_status(request, loan_id, new_status):
    require_role(request, 'leader', 'admin')
    with transaction.atomic():
        loan = Loan.objects.select_for_update().filter(pk=loan_id).first()
        if loan is None:
            raise NotFound('Loan not found')
        if request.user.role == 'leader' and request.user.group_id != loan.group_id:
            message = (
                'Cannot approve loan outside your group'
                if new_status == 'Active'
                else 'Cannot reject loan outside your group'
            )
            raise PermissionDenied(message)

        group = Group.objects.select_for_update().filter(pk=loan.group_id).first()
        member = Member.objects.select_for_update().filter(pk=loan.member_id).first()
        loan.status = new_status
        if new_status == 'Active':
            loan.approved_by_id = request.user.id
            loan.save(update_fields=['status', 'approved_by'])
        else:
            loan.save(update_fields=['status'])

        if member:
            user = User.objects.filter(
                name=member.name,
                group_id=member.group_id,
            ).first()
            if user:
                approved = new_status == 'Active'
                title = '🎉 Loan Approved!' if approved else '📋 Loan Application Rejected'
                message = (
                    f'Your loan application for ₹{loan.amount:,.0f} has been approved!'
                    if approved else
                    f'Your loan application for ₹{loan.amount:,.0f} was not approved. Please contact your leader.'
                )
                Notification.objects.create(
                    user=user,
                    group=group,
                    title=title,
                    message=message,
                    type='success' if approved else 'warning',
                    is_read=False,
                )
                if user.email:
                    email_body = (
                        f'<p>Dear {user.name},</p><p>{message}</p>'
                    )
                    transaction.on_commit(
                        lambda: _send_email(
                            user.email,
                            'Loan Approved - Smart Bachatgat'
                            if approved else 'Loan Application Rejected - Smart Bachatgat',
                            email_body,
                        ),
                        robust=True,
                    )


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def approve_loan(request, loan_id):
    _change_loan_status(request, loan_id, 'Active')
    return Response({'message': 'Loan approved'})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def reject_loan(request, loan_id):
    _change_loan_status(request, loan_id, 'Rejected')
    return Response({'message': 'Loan rejected'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def overdue_loans(request):
    mark_overdue_loans()
    loans = Loan.objects.filter(status='Overdue')
    if request.user.role == 'leader':
        loans = loans.filter(group_id=request.user.group_id)
    elif request.user.role == 'member':
        member = find_member_for_user(request.user)
        if member is None:
            return Response([])
        loans = loans.filter(member_id=member.id)
    return Response(list(loans.order_by('due_date').values()))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_loan(request, loan_id):
    mark_overdue_loans()
    loan = Loan.objects.filter(pk=loan_id).first()
    if loan is None:
        raise NotFound('Loan not found')
    if request.user.role == 'leader' and loan.group_id != request.user.group_id:
        raise PermissionDenied('Access denied')
    if request.user.role == 'member':
        member = find_member_for_user(request.user)
        if member is None or loan.member_id != member.id:
            raise PermissionDenied('Access denied')
    return Response(_loan_values(loan))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def overdue_summary_endpoint(request):
    mark_overdue_loans()
    query, error = validate_payload(
        OptionalGroupQuerySerializer,
        request.query_params,
        location='query',
    )
    if error:
        return error
    group_id = query.get('group_id')
    if request.user.role == 'leader':
        group_id = request.user.group_id
    elif request.user.role == 'member':
        raise PermissionDenied('Members cannot access this summary')
    return Response({
        'status': 'success',
        'data': get_overdue_summary(group_id),
        'timestamp': date.today().isoformat(),
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def overdue_list(request):
    mark_overdue_loans()
    query, error = validate_payload(
        OptionalGroupQuerySerializer,
        request.query_params,
        location='query',
    )
    if error:
        return error

    group_id = query.get('group_id')
    loans = Loan.objects.filter(
        status__in=('Active', 'Overdue', 'Default'),
        due_date__lt=date.today(),
        balance__gt=0,
    )
    if request.user.role == 'leader':
        loans = loans.filter(group_id=request.user.group_id)
    elif request.user.role == 'member':
        raise PermissionDenied('Members cannot access this list')
    elif group_id and request.user.role != 'admin':
        raise PermissionDenied('Only admin can filter by group')
    if group_id:
        loans = loans.filter(group_id=group_id)

    overdue = list(loans.order_by('due_date'))
    return Response({
        'status': 'success',
        'count': len(overdue),
        'data': [get_loan_details(loan) for loan in overdue],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def loan_details(request, loan_id):
    mark_overdue_loans()
    loan = Loan.objects.filter(pk=loan_id).first()
    if loan is None:
        raise NotFound('Loan not found')
    if request.user.role == 'leader' and loan.group_id != request.user.group_id:
        raise PermissionDenied('Access denied')
    if request.user.role == 'member':
        member = find_member_for_user(request.user)
        if member is None or loan.member_id != member.id:
            raise PermissionDenied('Access denied')
    return Response({
        'status': 'success',
        'data': get_loan_details(loan),
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def mark_loan_default(request, loan_id):
    require_role(request, 'leader', 'admin')
    with transaction.atomic():
        loan = Loan.objects.select_for_update().filter(pk=loan_id).first()
        if loan is None:
            raise NotFound('Loan not found')
        if request.user.role == 'leader' and loan.group_id != request.user.group_id:
            raise PermissionDenied('Cannot mark loan outside your group')

        group = Group.objects.select_for_update().filter(pk=loan.group_id).first()
        member = Member.objects.select_for_update().filter(pk=loan.member_id).first()
        _, fine_amount, _ = calculate_fine_amount(loan)
        loan.status = 'Default'
        notes = (loan.notes or '').strip()
        if notes:
            notes += '\n'
        notes += (
            f'[{date.today().isoformat()}] Manually marked as Default by '
            f'{request.user.name}. Final fine: ₹{fine_amount:.2f}'
        )
        loan.notes = notes
        loan.save(update_fields=['status', 'notes'])

        if member:
            user = User.objects.filter(member_id=member.member_id).first()
            if user:
                Notification.objects.create(
                    user=user,
                    group=group,
                    title='⚠️ Loan Status Changed to Default',
                    message=(
                        f'Your loan {loan.loan_id} has been marked as DEFAULT. '
                        f'Outstanding fine: ₹{fine_amount:.2f}. Please contact your group leader.'
                    ),
                    type='warning',
                    is_read=False,
                )
        result = get_loan_details(loan)
    return Response({
        'status': 'success',
        'message': 'Loan marked as default',
        'data': result,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def member_overdue_loans(request, member_id):
    require_role(request, 'leader', 'admin')
    mark_overdue_loans()
    member = Member.objects.filter(pk=member_id).first()
    if member is None:
        raise NotFound('Member not found')
    if request.user.role == 'leader' and member.group_id != request.user.group_id:
        raise PermissionDenied('Cannot access member outside your group')

    loans = list(Loan.objects.filter(
        member_id=member_id,
        status__in=('Overdue', 'Default'),
        balance__gt=0,
    ).order_by('due_date'))
    today = date.today()
    total_fine = sum(calculate_fine_amount(loan, today)[1] for loan in loans)
    total_balance = sum(loan.balance for loan in loans)
    return Response({
        'status': 'success',
        'member_id': member_id,
        'member_name': member.name,
        'overdue_count': len(loans),
        'total_balance': round(total_balance, 2),
        'total_fine': round(total_fine, 2),
        'total_due': round(total_balance + total_fine, 2),
        'loans': [get_loan_details(loan, today) for loan in loans],
    })
