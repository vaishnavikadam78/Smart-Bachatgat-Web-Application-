import random
import string
from datetime import date

from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import validate_payload
from core.models import Group, Member, User
from operations.models import Notification
from .models import Deposit, Loan, Payment, Repayment
from .serializers import PaymentCreatePayloadSerializer
from core.utils import _send_email, find_member_for_user


def _active_loan_for(member):
    return Loan.objects.select_for_update().filter(
        member_id=member.id,
        status__in=('Active', 'Overdue', 'Default', 'Severely Overdue'),
        balance__gt=0,
    ).order_by('id').first()


def _apply_loan_repayment(loan, member, amount, recorded_by_id):
    loan.amount_paid = (loan.amount_paid or 0) + amount
    loan.balance = loan.balance - amount
    if loan.balance <= 0:
        loan.balance = 0
        loan.status = 'Closed'
    loan.save(update_fields=['amount_paid', 'balance', 'status'])
    Repayment.objects.create(
        loan=loan,
        member=member,
        installment_amount=amount,
        payment_date=date.today(),
        remaining_balance=loan.balance,
        recorded_by_id=recorded_by_id,
    )


def _new_transaction_id():
    while True:
        candidate = 'TXN' + ''.join(random.choices(string.digits, k=10))
        if not Payment.objects.filter(transaction_id=candidate).exists():
            return candidate


def _schedule_payment_email(email, name, amount, transaction_id, payment_date, subject):
    body = (
        '<div style="font-family:Arial,sans-serif">'
        '<h2>Payment Confirmation</h2>'
        f'<p>Hello <strong>{name}</strong>, your payment was recorded.</p>'
        f'<p>Amount: ₹ {amount}<br>Transaction ID: {transaction_id}<br>'
        f'Date: {payment_date}</p></div>'
    )
    transaction.on_commit(
        lambda: _send_email(email, subject, body, html_body=body),
        robust=True,
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def initiate_payment(request):
    data, error = validate_payload(PaymentCreatePayloadSerializer, request.data)
    if error:
        return error

    try:
        with transaction.atomic():
            member = find_member_for_user(request.user, lock=True)
            if member is None:
                raise NotFound(
                    'Member profile not found. Ask your leader to add you to the group first.'
                )
            loan = None
            if data.get('purpose') == 'Loan Repayment':
                loan = _active_loan_for(member)
                if loan is None:
                    return Response(
                        {'detail': 'You have no active loan to repay.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if data['amount'] > loan.balance:
                    return Response(
                        {'detail': 'Amount is more than your loan balance.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            group = Group.objects.select_for_update().filter(pk=member.group_id).first()
            transaction_id = _new_transaction_id()
            payment_status = 'Success' if data['payment_type'] == 'Online' else 'Pending'

            Payment.objects.create(
                transaction_id=transaction_id,
                member=member,
                group_id=member.group_id,
                amount=data['amount'],
                payment_type=data['payment_type'],
                payment_mode=data.get('payment_mode'),
                status=payment_status,
                purpose=data.get('purpose'),
                notes=data.get('notes'),
            )

            if payment_status == 'Success':
                if data.get('purpose') == 'Loan Repayment':
                    _apply_loan_repayment(loan, member, data['amount'], request.user.id)
                else:
                    Deposit.objects.create(
                        member=member,
                        group_id=member.group_id,
                        amount=data['amount'],
                        date=date.today(),
                        description=(
                            f'{data["payment_type"]} Payment — '
                            f'{data.get("purpose") or "Savings"}'
                        ),
                        recorded_by_id=request.user.id,
                    )
                    member.total_savings = (member.total_savings or 0) + data['amount']
                    member.save(update_fields=['total_savings'])

                    if group:
                        group.total_savings = (group.total_savings or 0) + data['amount']
                        group.save(update_fields=['total_savings'])

                user = User.objects.filter(
                    member_id=member.member_id,
                    group_id=member.group_id,
                ).first()
                Notification.objects.create(
                    user_id=user.id if user else request.user.id,
                    group_id=member.group_id,
                    title='💳 Payment Successful',
                    message=(
                        (
                            f'Loan repayment of ₹{data["amount"]:,.0f} received. '
                            f'Your loan balance is updated. Transaction ID: {transaction_id}'
                        )
                        if data.get('purpose') == 'Loan Repayment'
                        else (
                            f'₹{data["amount"]:,.0f} payment received. '
                            f'Transaction ID: {transaction_id}'
                        )
                    ),
                    type='payment',
                )

            if member.email:
                _schedule_payment_email(
                    member.email,
                    member.name,
                    data['amount'],
                    transaction_id,
                    str(date.today()),
                    'Payment Receipt - Smart Bachatgat',
                )
            payment_result = {
                'transaction_id': transaction_id,
                'status': payment_status,
                'amount': data['amount'],
                'payment_type': data['payment_type'],
                'payment_mode': data.get('payment_mode'),
                'purpose': data.get('purpose'),
                'timestamp': str(date.today()),
                'message': (
                    (
                        'Loan repayment successful! Your loan balance is updated.'
                        if data.get('purpose') == 'Loan Repayment'
                        else 'Payment successful! Added to your savings.'
                    )
                    if payment_status == 'Success'
                    else 'Offline payment recorded. Leader will verify.'
                ),
            }
    except IntegrityError:
        return Response(
            {'detail': 'Payment could not be saved because a related record is missing.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(payment_result)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_payments(request):
    member = find_member_for_user(request.user)
    if member is None:
        return Response([])
    payments = Payment.objects.filter(
        member_id=member.id,
    ).order_by('-created_at').values()
    return Response(list(payments))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def group_payments(request, group_id):
    if request.user.role == 'leader' and request.user.group_id != group_id:
        return Response([])
    payments = Payment.objects.filter(
        group_id=group_id,
    ).order_by('-created_at').values()
    return Response(list(payments))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def verify_payment(request, payment_id):
    if request.user.role == 'member':
        raise PermissionDenied('Members cannot verify payments')

    with transaction.atomic():
        payment = Payment.objects.select_for_update().filter(pk=payment_id).first()
        if payment is None:
            raise NotFound('Payment not found')
        if request.user.role == 'leader' and request.user.group_id != payment.group_id:
            raise PermissionDenied('Cannot verify payments outside your group')
        if payment.status != 'Pending':
            return Response(
                {'detail': 'This payment is already verified.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        member = Member.objects.select_for_update().filter(pk=payment.member_id).first()
        group = Group.objects.select_for_update().filter(pk=payment.group_id).first()
        if payment.purpose == 'Loan Repayment':
            loan = _active_loan_for(member) if member else None
            if member is None or loan is None or payment.amount > loan.balance:
                return Response(
                    {
                        'detail': (
                            'No matching loan balance for this repayment. '
                            'Check the loan before verifying.'
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            _apply_loan_repayment(loan, member, payment.amount, request.user.id)
            payment.status = 'Success'
            payment.save(update_fields=['status'])

            user = User.objects.filter(
                member_id=member.member_id,
                group_id=member.group_id,
            ).first()
            if user:
                Notification.objects.create(
                    user=user,
                    group_id=member.group_id,
                    title='💳 Payment Verified',
                    message=(
                        f'Your loan repayment of ₹{payment.amount:,.0f} has been verified. '
                        f'Your loan balance is updated. Transaction ID: {payment.transaction_id}'
                    ),
                    type='payment',
                )
                if user.email:
                    _schedule_payment_email(
                        user.email,
                        user.name,
                        payment.amount,
                        payment.transaction_id,
                        str(date.today()),
                        'Payment Verified - Smart Bachatgat',
                    )
            return Response({'message': 'Loan repayment verified and applied to the loan.'})

        payment.status = 'Success'
        payment.save(update_fields=['status'])

        Deposit.objects.create(
            member_id=payment.member_id,
            group_id=payment.group_id,
            amount=payment.amount,
            date=date.today(),
            description=f'Offline Payment Verified — {payment.transaction_id}',
            recorded_by_id=request.user.id,
        )

        if member:
            member.total_savings = (member.total_savings or 0) + payment.amount
            member.save(update_fields=['total_savings'])
            user = User.objects.filter(
                member_id=member.member_id,
                group_id=member.group_id,
            ).first()
            if user:
                Notification.objects.create(
                    user=user,
                    group_id=member.group_id,
                    title='💳 Payment Verified',
                    message=(
                        f'Your offline payment of ₹{payment.amount:,.0f} has been verified. '
                        f'Transaction ID: {payment.transaction_id}'
                    ),
                    type='payment',
                )
                if user.email:
                    _schedule_payment_email(
                        user.email,
                        user.name,
                        payment.amount,
                        payment.transaction_id,
                        str(date.today()),
                        'Payment Verified - Smart Bachatgat',
                    )

        if group:
            group.total_savings = (group.total_savings or 0) + payment.amount
            group.save(update_fields=['total_savings'])

    return Response({'message': 'Payment verified and added to savings'})
