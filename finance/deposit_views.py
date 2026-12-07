from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import validate_payload
from core.models import Group, Member
from .models import Deposit
from .serializers import DepositPayloadSerializer
from core.utils import find_member_for_user


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_deposits(request, group_id):
    if request.user.role == 'leader' and request.user.group_id != group_id:
        return Response([])
    deposits = Deposit.objects.filter(group_id=group_id).order_by('-date').values()
    return Response(list(deposits))


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def add_deposit(request):
    data, error = validate_payload(DepositPayloadSerializer, request.data)
    if error:
        return error
    if request.user.role == 'leader' and request.user.group_id != data['group_id']:
        raise PermissionDenied('Cannot add deposit to another group')

    try:
        with transaction.atomic():
            member = Member.objects.select_for_update().filter(pk=data['member_id']).first()
            if member is None:
                raise NotFound('Member not found')
            group = Group.objects.select_for_update().filter(pk=data['group_id']).first()
            if group is None:
                raise NotFound('Group not found')

            deposit = Deposit.objects.create(
                member=member,
                group=group,
                amount=data['amount'],
                date=data['date'],
                description=data['description'],
                recorded_by_id=request.user.id,
            )
            member.total_savings = (member.total_savings or 0) + data['amount']
            member.save(update_fields=['total_savings'])
            group.total_savings = (group.total_savings or 0) + data['amount']
            group.save(update_fields=['total_savings'])
            result = Deposit.objects.filter(pk=deposit.pk).values().get()
    except IntegrityError:
        return Response(
            {'detail': 'Deposit could not be saved because a related record was not found.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    return Response(result, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_savings(request):
    return _my_deposits_response(request)


def _my_deposits_response(request):
    member = find_member_for_user(request.user)
    if member is None:
        return Response([])
    deposits = Deposit.objects.filter(member_id=member.id).order_by('-date').values()
    return Response(list(deposits))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_deposits(request):
    return _my_deposits_response(request)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_deposit(request, deposit_id):
    with transaction.atomic():
        deposit = Deposit.objects.select_for_update().filter(pk=deposit_id).first()
        if deposit is None:
            raise NotFound('Not found')
        if request.user.role == 'leader' and deposit.group_id != request.user.group_id:
            raise PermissionDenied('Cannot delete deposits outside your group')
        if request.user.role == 'member':
            raise PermissionDenied('Members cannot delete deposits')
        deposit.delete()
    return Response({'message': 'Deleted'})
