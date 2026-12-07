from django.urls import path

from . import group_views, meeting_views, member_views, scheme_views


urlpatterns = [
    path('groups/available/for-leader', group_views.available_groups_for_leader, name='groups-available-for-leader'),
    path('groups/', group_views.groups_collection, name='groups-list-create'),
    path('groups/<int:group_id>', group_views.group_detail, name='groups-detail'),
    path('members/group/<int:group_id>', member_views.get_members, name='members-by-group'),
    path('members/my-group', member_views.my_group_members, name='members-my-group'),
    path('members/all', member_views.get_all_members, name='members-all'),
    path('members/', member_views.add_member, name='members-create'),
    path('members/approve/<str:username>', member_views.approve_member, name='members-approve'),
    path('members/<int:member_id>', member_views.member_detail, name='members-detail'),
    path('meetings/group/<int:group_id>', meeting_views.get_meetings, name='meetings-by-group'),
    path('meetings/all', meeting_views.get_all_meetings, name='meetings-all'),
    path('meetings/upcoming-alerts', meeting_views.upcoming_alerts, name='meetings-upcoming-alerts'),
    path('meetings/', meeting_views.create_meeting, name='meetings-create'),
    path('meetings/<int:meeting_id>/attendance', meeting_views.update_attendance, name='meetings-attendance'),
    path('meetings/<int:meeting_id>', meeting_views.delete_meeting, name='meetings-delete'),
    path('schemes/admin/applications', scheme_views.admin_applications, name='schemes-admin-applications'),
    path(
        'schemes/admin/applications/<int:app_id>/status',
        scheme_views.admin_update_status,
        name='schemes-admin-update-status',
    ),
    path('schemes/categories', scheme_views.get_categories, name='schemes-categories'),
    path('schemes/my-applications', scheme_views.my_applications, name='schemes-my-applications'),
    path('schemes/', scheme_views.get_schemes, name='schemes-list'),
    path('schemes/<int:scheme_id>/apply', scheme_views.apply_scheme, name='schemes-apply'),
    path('schemes/<int:app_id>/status', scheme_views.update_status, name='schemes-update-status'),
]
