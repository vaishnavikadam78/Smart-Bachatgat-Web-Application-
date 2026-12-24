from django.urls import path

from . import views


urlpatterns = [
    path('auth/login', views.login, name='auth-login'),

    path('auth/register', views.register, name='auth-register'),

    path('auth/create-leader', views.admin_create_leader, 
    name='auth-create-leader'),
    
    path('auth/register-leader', views.register_leader, name='auth-register-leader'),

    path('auth/check-invite-code', views.check_invite_code, name='auth-check-invite-code'),

    path('auth/member', views.register_member, name='auth-register-member'),

    path('auth/leaders', views.get_leaders, name='auth-leaders'),
    path('auth/users', views.get_users, name='auth-users'),
    path('auth/users/<int:user_id>', views.delete_user, name='auth-delete-user'),
    path(
        'auth/users/<int:user_id>/toggle-status',
        views.toggle_user_status,
        name='auth-toggle-user-status',
    ),
    path('auth/check-users', views.check_users, name='auth-check-users'),

    path('auth/request-password-reset', views.request_password_reset, name='auth-request-password-reset'),
    path('auth/verify-otp', views.verify_otp, name='auth-verify-otp'),
    path('auth/reset-password', views.reset_password, name='auth-reset-password'),
    path('auth/verify-email', views.verify_email, name='auth-verify-email'),
    path('auth/verify-email-otp', views.verify_email_otp, name='auth-verify-email-otp'),

    path('members/my-profile', views.my_profile, name='member-my-profile'),
]
