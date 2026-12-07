from .models import Notification


def create_loan_overdue_notifications(loan, member, member_user, group, days_overdue, fine_amount):
    if member_user:
        Notification.objects.create(
            user=member_user,
            group_id=loan.group_id,
            title=f'⚠️ Loan Overdue - Fine: ₹{fine_amount:.2f}',
            message=(
                f'Loan {loan.loan_id} is {days_overdue} days overdue. '
                f'Fine accumulated: ₹{fine_amount:.2f}. Please make repayment soon.'
            ),
            type='warning',
            is_read=False,
        )
    if group and group.leader_id:
        Notification.objects.create(
            user_id=group.leader_id,
            group=group,
            title=f'⚠️ Member Loan Overdue: {member.name}',
            message=(
                f'Loan {loan.loan_id} ({loan.amount:,.0f}) is {days_overdue} days overdue '
                f'with fine: ₹{fine_amount:.2f}.'
            ),
            type='warning',
            is_read=False,
        )
