import re
from datetime import date

from django.db import transaction

from core.models import Group, Member, User
from .models import Loan


DAILY_FINE_RATE = 0.5
MAX_FINE_CAP = 20.0
OVERDUE_THRESHOLD_DAYS = 1
_FINE_NOTE_RE = re.compile(r'^\[(\d{4}-\d{2}-\d{2})\] Fine: ₹([0-9]+(?:\.[0-9]+)?)')


def calculate_fine_amount(loan, today=None):
    if not loan.due_date or loan.status == 'Closed':
        return 0, 0.0, 'No Fine'

    today = today or date.today()
    days_overdue = max(0, (today - loan.due_date).days)
    if days_overdue == 0:
        return 0, 0.0, 'On Time'
    if days_overdue < OVERDUE_THRESHOLD_DAYS:
        return days_overdue, 0.0, 'Grace Period'

    base_fine = days_overdue * DAILY_FINE_RATE
    max_allowed_fine = (loan.amount * MAX_FINE_CAP) / 100.0
    fine_amount = min(base_fine, max_allowed_fine)
    if days_overdue <= 15:
        overdue_status = 'Overdue'
    elif days_overdue <= 30:
        overdue_status = 'Default'
    else:
        overdue_status = 'Severely Overdue'
    return days_overdue, fine_amount, overdue_status


def _stored_fine(notes):
    matches = _FINE_NOTE_RE.findall(notes or '')
    return float(matches[-1][1]) if matches else 0.0


def mark_overdue_loans():
    today = date.today()
    with transaction.atomic():
        loans = list(
            Loan.objects.select_for_update().filter(
                status__in=('Active', 'Overdue'),
                due_date__lt=today,
                balance__gt=0,
            ).order_by('id')
        )
        for loan in loans:
            days_overdue, fine_amount, calculated_status = calculate_fine_amount(loan, today)
            new_status = (
                calculated_status
                if calculated_status in ('Overdue', 'Default', 'Severely Overdue')
                else loan.status
            )
            previous_fine = _stored_fine(loan.notes)
            note = (
                f'[{today.isoformat()}] Fine: ₹{fine_amount:.2f} '
                f'(Days overdue: {days_overdue})'
            )
            notes = loan.notes or ''
            if not notes.splitlines() or notes.splitlines()[-1] != note:
                notes = f'{notes.rstrip()}\n{note}'.lstrip()

            changed = new_status != loan.status or notes != (loan.notes or '')
            if changed:
                loan.status = new_status
                loan.notes = notes
                loan.save(update_fields=['status', 'notes'])

            if fine_amount <= previous_fine + 5.0:
                continue
            member = Member.objects.filter(pk=loan.member_id).first()
            if member is None:
                continue
            member_user = User.objects.filter(member_id=member.member_id).first()
            group = Group.objects.filter(pk=loan.group_id).first()
            from operations.services import create_loan_overdue_notifications

            create_loan_overdue_notifications(
                loan,
                member,
                member_user,
                group,
                days_overdue,
                fine_amount,
            )
    return len(loans)


def get_overdue_summary(group_id=None):
    today = date.today()
    loans = Loan.objects.filter(
        status__in=('Active', 'Overdue', 'Default'),
        due_date__lt=today,
        balance__gt=0,
    )
    if group_id:
        loans = loans.filter(group_id=group_id)

    rows = list(loans)
    total_overdue_amount = 0.0
    total_fine_amount = 0.0
    overdue_count = 0
    default_count = 0
    for loan in rows:
        _, fine_amount, overdue_status = calculate_fine_amount(loan, today)
        total_overdue_amount += loan.balance
        total_fine_amount += fine_amount
        if overdue_status == 'Overdue':
            overdue_count += 1
        elif overdue_status in ('Default', 'Severely Overdue'):
            default_count += 1

    return {
        'total_overdue_loans': len(rows),
        'overdue_count': overdue_count,
        'default_count': default_count,
        'total_overdue_amount': round(total_overdue_amount, 2),
        'total_fine_amount': round(total_fine_amount, 2),
        'avg_days_overdue': (
            sum((today - loan.due_date).days for loan in rows) / len(rows)
            if rows else 0
        ),
    }


def get_loan_details(loan, today=None):
    today = today or date.today()
    days_overdue, fine_amount, overdue_status = calculate_fine_amount(loan, today)
    return {
        'id': loan.id,
        'loan_id': loan.loan_id,
        'member_id': loan.member_id,
        'amount': loan.amount,
        'balance': loan.balance,
        'disbursed_date': loan.disbursed_date.isoformat() if loan.disbursed_date else None,
        'due_date': loan.due_date.isoformat() if loan.due_date else None,
        'status': loan.status,
        'is_overdue': loan.status in ('Overdue', 'Default', 'Severely Overdue'),
        'days_overdue': days_overdue,
        'fine_amount': round(fine_amount, 2),
        'overdue_status': overdue_status,
        'total_due': round((loan.balance + fine_amount), 2),
        'created_at': loan.created_at.isoformat() if loan.created_at else None,
    }
