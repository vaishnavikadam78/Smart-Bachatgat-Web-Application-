from django.urls import path

from . import admin_views, dashboard_views, notification_views, report_views


urlpatterns = [
    path('reports/mis/<int:group_id>', report_views.generate_mis, name='reports-mis'),
    path('reports/pdf/member', report_views.generate_member_pdf, name='reports-member-pdf'),
    path('reports/pdf/group/<int:group_id>', report_views.generate_group_pdf, name='reports-group-pdf'),
    path('dashboard/admin', dashboard_views.admin_dashboard, name='dashboard-admin'),
    path('dashboard/leader/<int:group_id>', dashboard_views.leader_dashboard, name='dashboard-leader'),
    path('dashboard/member', dashboard_views.member_dashboard, name='dashboard-member'),
    path('notifications/group-reminder', notification_views.group_reminder, name='notifications-group-reminder'),
    path('notifications/run-scheduler', notification_views.run_scheduler, name='notifications-run-scheduler'),
    path('notifications/mode', notification_views.get_notification_mode, name='notifications-mode'),
    path('notifications/my', notification_views.get_my_notifications, name='notifications-mine'),
    path('notifications/unread-count', notification_views.unread_count, name='notifications-unread-count'),
    path('notifications/mark-read/<int:notif_id>', notification_views.mark_read, name='notifications-mark-read'),
    path('notifications/mark-all-read', notification_views.mark_all_read, name='notifications-mark-all-read'),
    path(
        'notifications/check-meeting-alerts',
        notification_views.check_meeting_alerts,
        name='notifications-meeting-alerts',
    ),
    path('admin/reset/all-data', admin_views.reset_all_data, name='admin-reset-all-data'),
    path('admin/reset/member-data', admin_views.reset_member_data, name='admin-reset-member-data'),
    path('admin/reset/loans', admin_views.reset_loans, name='admin-reset-loans'),
    path('admin/reset/transactions', admin_views.reset_transactions, name='admin-reset-transactions'),
    path('admin/stats', admin_views.get_admin_stats, name='admin-stats'),
    path('admin/members', admin_views.get_all_members_with_leader, name='admin-members'),
    path('admin/leaders', admin_views.get_all_leaders_with_group, name='admin-leaders'),
    path('admin/groups-detailed', admin_views.get_all_groups_detailed, name='admin-groups-detailed'),
]
