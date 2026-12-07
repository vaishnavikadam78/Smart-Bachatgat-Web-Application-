from django.urls import path

from . import deposit_views, loan_views, payment_views, repayment_views


urlpatterns = [
    path('deposits/group/<int:group_id>', deposit_views.get_deposits, name='deposits-by-group'),
    path('deposits/my-savings', deposit_views.my_savings, name='deposits-my-savings'),
    path('deposits/my-deposits', deposit_views.my_deposits, name='deposits-my-deposits'),
    path('deposits/', deposit_views.add_deposit, name='deposits-create'),
    path('deposits/<int:deposit_id>', deposit_views.delete_deposit, name='deposits-delete'),
    path('loans/group/<int:group_id>', loan_views.loans_by_group, name='loans-by-group'),
    path('loans/', loan_views.loan_collection, name='loans-list-create'),
    path('loans/apply', loan_views.apply_loan, name='loans-apply'),
    path('loans/my-loans', loan_views.my_loans, name='loans-my-loans'),
    path('loans/<int:loan_id>/approve', loan_views.approve_loan, name='loans-approve'),
    path('loans/<int:loan_id>/reject', loan_views.reject_loan, name='loans-reject'),
    path('loans/overdue', loan_views.overdue_loans, name='loans-overdue'),
    path('loans/overdue/summary', loan_views.overdue_summary_endpoint, name='loans-overdue-summary'),
    path('loans/overdue/list', loan_views.overdue_list, name='loans-overdue-list'),
    path('loans/<int:loan_id>/details', loan_views.loan_details, name='loans-details'),
    path('loans/<int:loan_id>/mark-default', loan_views.mark_loan_default, name='loans-mark-default'),
    path('loans/member/<int:member_id>/overdue', loan_views.member_overdue_loans, name='loans-member-overdue'),
    path('loans/<int:loan_id>', loan_views.get_loan, name='loans-detail'),
    path('repayments/', repayment_views.add_repayment, name='repayments-create'),
    path('repayments/loan/<int:loan_id>', repayment_views.repayments_for_loan, name='repayments-by-loan'),
    path('repayments/my-repayments', repayment_views.my_repayments, name='repayments-mine'),
    path('payments/initiate', payment_views.initiate_payment, name='payments-initiate'),
    path('payments/my-payments', payment_views.my_payments, name='payments-mine'),
    path('payments/group/<int:group_id>', payment_views.group_payments, name='payments-by-group'),
    path('payments/<int:payment_id>/verify', payment_views.verify_payment, name='payments-verify'),
]
