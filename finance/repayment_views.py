from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role, validate_payload
from core.models import Group, Member
from .models import Loan, Repayment
from .serializers import RepaymentPayloadSerializer
from core.utils import find_member_for_user


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_repayment(request):
    require_role(request, 'admin', 'leader')
    data, error = validate_payload(RepaymentPayloadSerializer, request.data)
    if error:
        return error

    try:
        with transaction.atomic():
            loan = Loan.objects.select_for_update().filter(pk=data['loan_id']).first()
            if loan is None:
                raise NotFound('Loan not found')
            if loan.status == 'Closed':
                return Response(
                    {'detail': 'Loan already fully paid'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            member = Member.objects.select_for_update().filter(pk=data['member_id']).first()
            if member is None:
                raise NotFound('Member not found')
            group = Group.objects.select_for_update().filter(pk=loan.group_id).first()
            if group is None:
                raise NotFound('Group not found')

            amount_paid = (loan.amount_paid or 0) + data['installment_amount']
            balance = loan.balance - data['installment_amount']
            if balance <= 0:
                balance = 0
                loan.status = 'Closed'
            loan.amount_paid = amount_paid
            loan.balance = balance
            loan.save(update_fields=['amount_paid', 'balance', 'status'])

            repayment = Repayment.objects.create(
                loan=loan,
                member=member,
                installment_amount=data['installment_amount'],
                payment_date=data['payment_date'],
                remaining_balance=balance,
                recorded_by_id=request.user.id,
            )
            result = Repayment.objects.filter(pk=repayment.pk).values().get()
    except IntegrityError:
        return Response(
            {'detail': 'Repayment could not be saved because a related record was not found.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def repayments_for_loan(request, loan_id):
    loan = Loan.objects.filter(pk=loan_id).first()
    if loan is None:
        raise NotFound('Loan not found')
    if request.user.role == 'leader' and loan.group_id != request.user.group_id:
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied('Access denied')
    if request.user.role == 'member':
        member = find_member_for_user(request.user)
        if member is None or loan.member_id != member.id:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Access denied')
    repayments = Repayment.objects.filter(loan_id=loan_id).order_by('-payment_date').values()
    return Response(list(repayments))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_repayments(request):
    member = find_member_for_user(request.user)
    if member is None:
        return Response([])
    loan_ids = Loan.objects.filter(member_id=member.id).values_list('id', flat=True)
    repayments = Repayment.objects.filter(
        loan_id__in=loan_ids,
    ).order_by('-payment_date').values()
    return Response(list(repayments))
