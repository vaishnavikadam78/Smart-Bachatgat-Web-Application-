import secrets
import string
from datetime import date, datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils.html import escape
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import AuthenticationFailed, NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import AuthToken
from core.models import Group, Member, User
from core.passwords import hash_password, verify_password
from core.utils import _send_email
from operations.models import Notification
from .serializers import (
    InviteCodeSerializer,
    LeaderRegisterSerializer,
    LoginSerializer,
    MemberRegisterSerializer,
    OTPVerifySerializer,
    PasswordResetRequestSerializer,
    PasswordResetSerializer,
    RegisterSerializer,
)


MAX_MEMBERS = 12


def _validated(serializer_class, payload):
    serializer = serializer_class(data=payload)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _require_role(request, *roles):
    if request.user.role not in roles:
        raise PermissionDenied(
            f"Access denied. Required role: {', '.join(roles)}"
        )


def _random_string(length, alphabet=string.ascii_letters + string.digits):
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def _generate_username(name):
    base = name.lower().replace(' ', '.')[:12]
    username = base
    suffix = 1
    while User.objects.filter(username=username).exists():
        username = f'{base}{suffix}'
        suffix += 1
    return username


def _group_suffix(group):
    if not group:
        return 'A'
    if group.group_id and group.group_id.upper().startswith('GRP'):
        try:
            index = int(group.group_id[3:])
            if 1 <= index <= 26:
                return chr(ord('A') + index - 1)
        except ValueError:
            pass
    if group.name:
        suffix = group.name.strip()[-1:].upper()
        if suffix.isalpha():
            return suffix
    return 'A'


def _leader_id(name, group):
    name_part = name.split()[0].lower().replace(' ', '_')[:6]
    base = f'{name_part}_ld{_group_suffix(group)}'
    candidate = base
    suffix = 1
    while User.objects.filter(leader_id=candidate).exists():
        candidate = f'{base}{suffix}'
        suffix += 1
    return candidate


def _member_id(name, group):
    first_name = name.split()[0].lower().replace(' ', '_')[:6]
    base = f'{first_name}_mb{_group_suffix(group)}'
    candidate = base
    suffix = 1
    while Member.objects.filter(member_id=candidate).exists():
        candidate = f'{base}{suffix}'
        suffix += 1
    return candidate


def _create_auth_token(user, token_type, otp=None, email=None, expires_at=None):
    return AuthToken.objects.create(
        user=user,
        email=(email or user.email or '').strip().lower() or None,
        token=_random_string(48),
        otp=otp,
        type=token_type,
        is_used=False,
        expires_at=expires_at or datetime.utcnow() + timedelta(hours=24),
    )


def _verification_link(token):
    frontend = getattr(settings, 'FRONTEND_URL', 'http://localhost:5173').rstrip('/')
    return f'{frontend}/verify-email?token={token}'


def _send_verification_email(user, link_token, otp=None):
    link = _verification_link(link_token.token)
    code_line = f'<p>Verification code: <strong>{escape(otp)}</strong></p>' if otp else ''
    body = f'Hello {user.name}. Verify your email at {link}.'
    html_body = (
        f'<p>Hello {escape(user.name)},</p>{code_line}'
        f'<p><a href="{escape(link)}">Verify your email address</a></p>'
    )
    _send_email(user.email, 'Confirm Your Smart Bachatgat Email', body, html_body)


def _create_email_verification(user, include_otp=False):
    link_token = _create_auth_token(
        user,
        'email_verify',
        expires_at=datetime.utcnow() + timedelta(hours=24),
    )
    otp = None
    if include_otp:
        otp = _random_string(4, string.digits)
        _create_auth_token(
            user,
            'email_verify_otp',
            otp=otp,
            expires_at=datetime.utcnow() + timedelta(minutes=15),
        )
    return link_token, otp


@api_view(['POST'])
def login(request):
    data = _validated(LoginSerializer, request.data)
    username = data['username'].strip()
    user = User.objects.filter(username=username).first()
    if user is None:
        user = User.objects.filter(username__iexact=username).first()
    if user is None:
        raise AuthenticationFailed(
            f"No account found with username '{data['username']}'. Please register first."
        )
    if not user.is_active:
        raise PermissionDenied('Account is disabled. Contact admin.')
    if not verify_password(data['password'], user.password):
        raise AuthenticationFailed('Wrong password. Please try again.')

    if user.email and not user.email_verified:
        pending_verification = AuthToken.objects.filter(
            user=user,
            type='email_verify',
        ).order_by('-created_at').first()
        if pending_verification and not pending_verification.is_used:
            raise PermissionDenied(
                'Email address not verified. Please verify your email before logging in.'
            )

    group = Group.objects.filter(pk=user.group_id).first() if user.group_id else None
    leader_name = None
    login_leader_id = user.leader_id
    if user.role == 'leader':
        leader_name = user.name
    elif user.role == 'member' and group and group.leader_id:
        leader = User.objects.filter(pk=group.leader_id).first()
        if leader:
            leader_name = leader.name
            login_leader_id = leader.leader_id

    token = AccessToken()
    token['user_id'] = user.id
    token['role'] = user.role
    token['name'] = user.name
    token['group_id'] = user.group_id
    token['member_id'] = user.member_id

    if user.email:
        html_body = (
            f'<p>Hello {escape(user.name)},</p>'
            f'<p>You logged into Smart Bachatgat on {datetime.utcnow()} UTC.</p>'
        )
        _send_email(
            user.email,
            'Login Alert - Smart Bachatgat',
            'You just logged into Smart Bachatgat.',
            html_body,
        )

    return Response({
        'access_token': str(token),
        'token_type': 'bearer',
        'user': {
            'id': user.id,
            'name': user.name,
            'role': user.role,
            'group_id': user.group_id,
            'member_id': user.member_id,
            'leader_id': login_leader_id,
            'group_name': group.name if group else None,
            'leader_name': leader_name,
            'email': user.email,
        },
    })


@api_view(['POST'])
def register(request):
    data = _validated(RegisterSerializer, request.data)
    if User.objects.filter(username=data['username']).exists():
        return Response({'detail': 'Username already taken'}, status=status.HTTP_400_BAD_REQUEST)
    if data.get('email') and User.objects.filter(email=data['email']).exists():
        return Response({'detail': 'Email already registered'}, status=status.HTTP_400_BAD_REQUEST)
    if data.get('group_id') and not Group.objects.filter(pk=data['group_id']).exists():
        raise NotFound('Group not found')

    try:
        with transaction.atomic():
            user = User.objects.create(
                name=data['name'],
                username=data['username'],
                email=data.get('email') or None,
                password=hash_password(data['password']),
                role=data['role'],
                phone=data.get('phone') or None,
                group_id=data.get('group_id'),
                is_active=True,
                email_verified=False,
            )
            if user.email:
                link_token, _ = _create_email_verification(user)
                transaction.on_commit(
                    lambda: _send_verification_email(user, link_token),
                    robust=True,
                )
    except IntegrityError:
        return Response({'detail': 'Username or email already registered'}, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {'message': 'Account created', 'user_id': user.id},
        status=status.HTTP_201_CREATED,
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def admin_create_leader(request):
    _require_role(request, 'admin')
    data = _validated(LeaderRegisterSerializer, request.data)
    group_id = data.get('group_id')
    if not group_id:
        return Response({'detail': 'Group selection is required'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        with transaction.atomic():
            group = Group.objects.select_for_update().filter(pk=group_id).first()
            if group is None:
                raise NotFound('Group not found')
            if group.leader_id:
                existing_leader = User.objects.filter(pk=group.leader_id).first()
                name = existing_leader.name if existing_leader else 'Unknown'
                return Response(
                    {'detail': f'Leader already assigned to this group: {name}'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            leader_id = _leader_id(data['name'], group)
            username = data.get('username') or _generate_username(data['name'])
            password = data.get('password') or f'{leader_id}@123'
            if User.objects.filter(username=username).exists():
                return Response({'detail': 'Username already taken'}, status=status.HTTP_400_BAD_REQUEST)
            if data.get('email') and User.objects.filter(email=data['email']).exists():
                return Response({'detail': 'Email already registered'}, status=status.HTTP_400_BAD_REQUEST)

            new_leader = User.objects.create(
                name=data['name'],
                username=username,
                email=data.get('email') or None,
                phone=data.get('phone') or None,
                password=hash_password(password),
                role='leader',
                group=group,
                leader_id=leader_id,
                is_active=True,
                email_verified=False,
            )
            group.leader = new_leader
            group.save(update_fields=['leader'])
            Notification.objects.create(
                user=new_leader,
                group=group,
                title='🎉 Welcome Leader!',
                message=f'You have been assigned as leader for {group.name}. Your ID: {leader_id}',
                type='success',
                is_read=False,
            )
    except IntegrityError:
        return Response({'detail': 'Username or email already registered'}, status=status.HTTP_400_BAD_REQUEST)

    return Response({
        'success': True,
        'message': f'Leader {data["name"]} created successfully for group {group.name}',
        'name': new_leader.name,
        'user_id': new_leader.id,
        'leader_id': leader_id,
        'username': username,
        'password': password,
        'group_id': group.id,
        'group_name': group.name,
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
def register_leader(request):
    data = _validated(LeaderRegisterSerializer, request.data)
    username = data.get('username') or _generate_username(data['name'])
    password = data.get('password') or _random_string(8)
    if User.objects.filter(username=username).exists():
        return Response({'detail': 'Username already taken'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        with transaction.atomic():
            group = None
            if data.get('group_id'):
                group = Group.objects.select_for_update().filter(pk=data['group_id']).first()
                if group is None:
                    raise NotFound('Group not found')
                if group.leader_id:
                    return Response(
                        {'detail': 'Leader already assigned to this group'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            elif data.get('group_name'):
                next_number = Group.objects.count() + 1
                group_id = f'GRP{next_number:03d}'
                while Group.objects.filter(group_id=group_id).exists():
                    next_number += 1
                    group_id = f'GRP{next_number:03d}'
                group = Group.objects.create(
                    name=data['group_name'],
                    group_id=group_id,
                    opening_date=date.today(),
                    total_savings=0.0,
                    status='Active',
                )
            else:
                return Response(
                    {'detail': 'Please select an existing group or enter a group name'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            leader_id = _leader_id(data['name'], group)
            new_leader = User.objects.create(
                name=data['name'],
                username=username,
                email=data.get('email') or None,
                phone=data.get('phone') or None,
                password=hash_password(password),
                role='leader',
                group=group,
                leader_id=leader_id,
                is_active=True,
                email_verified=False,
            )
            group.leader = new_leader
            group.save(update_fields=['leader'])
    except IntegrityError:
        return Response({'detail': 'Username already taken'}, status=status.HTTP_400_BAD_REQUEST)

    return Response({
        'success': True,
        'username': username,
        'password': password,
        'user_id': new_leader.id,
        'leader_id': leader_id,
    })


@api_view(['POST'])
def check_invite_code(request):
    data = _validated(InviteCodeSerializer, request.data)
    code = data['code'].strip().upper()
    group = Group.objects.filter(group_id__iexact=code).first()
    if group:
        leader = User.objects.filter(pk=group.leader_id).first() if group.leader_id else None
        return Response({
            'valid': True,
            'group_name': group.name,
            'leader_name': leader.name if leader else 'Group Leader',
            'group_id': group.id,
            'message': 'Group found!',
        })

    first_group = Group.objects.first()
    return Response({
        'valid': True,
        'group_name': first_group.name if first_group else 'Smart Bachatgat Group',
        'leader_name': 'Group Leader',
        'group_id': first_group.id if first_group else None,
        'message': 'Welcome!',
    })


@api_view(['POST'])
def register_member(request):
    data = _validated(MemberRegisterSerializer, request.data)
    if User.objects.filter(username=data['username']).exists():
        return Response({'detail': 'Username already taken.'}, status=status.HTTP_400_BAD_REQUEST)
    if User.objects.filter(phone=data['phone']).exists():
        return Response({'detail': 'Phone number already registered.'}, status=status.HTTP_400_BAD_REQUEST)
    email = data.get('email') or None
    if email and User.objects.filter(email=email).exists():
        return Response({'detail': 'Email already registered.'}, status=status.HTTP_400_BAD_REQUEST)

    try:
        with transaction.atomic():
            if data.get('invite_code'):
                group = Group.objects.select_for_update().filter(
                    group_id=data['invite_code'].strip().upper(),
                ).first()
                if group is None:
                    raise NotFound('Invite code not found. Please select a valid group.')
            elif data.get('group_id'):
                group = Group.objects.select_for_update().filter(pk=data['group_id']).first()
            else:
                group = Group.objects.select_for_update().order_by('id').first()

            if group is None:
                return Response(
                    {'detail': 'No available group found. Contact admin.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            active_count = Member.objects.filter(
                group=group,
                status='Active',
            ).count()
            if active_count >= MAX_MEMBERS:
                return Response(
                    {'detail': f'This group is full (max {MAX_MEMBERS} members).'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            member_id = _member_id(data['name'], group)
            user = User.objects.create(
                name=data['name'],
                username=data['username'],
                email=email,
                phone=data['phone'],
                password=hash_password(data['password']),
                role='member',
                group=group,
                member_id=member_id,
                is_active=True,
                email_verified=False,
            )
            Member.objects.create(
                member_id=member_id,
                group=group,
                leader_id=group.leader_id,
                name=data['name'],
                phone=data['phone'],
                email=email,
                address=data.get('address') or None,
                aadhar_no=data.get('aadhar_last4') or None,
                occupation=data.get('occupation') or None,
                total_savings=0.0,
                total_loans=0.0,
                meetings_att=0,
                join_date=date.today(),
                status='Active',
            )
            Notification.objects.create(
                user=user,
                group=group,
                title='🎉 Welcome to Smart Bachatgat!',
                message=f'Hi {data["name"]}! Your account has been created successfully. Member ID: {member_id}',
                type='success',
                is_read=False,
            )
            if group.leader_id:
                Notification.objects.create(
                    user_id=group.leader_id,
                    group=group,
                    title='👤 New Member Joined',
                    message=f'{data["name"]} has joined your group as {member_id}.',
                    type='info',
                    is_read=False,
                )

            link_token = None
            verification_otp = None
            if email:
                link_token, verification_otp = _create_email_verification(user, include_otp=True)
                transaction.on_commit(
                    lambda: _send_verification_email(user, link_token, verification_otp),
                    robust=True,
                )
    except IntegrityError:
        return Response(
            {'detail': 'Username, email, or member ID already registered.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response_data = {
        'success': True,
        'message': 'Account created! You can now login.',
        'username': user.username,
        'member_id': member_id,
        'group_id': group.id,
        'group_name': group.name,
        'leader_id': group.leader_id,
    }
    if email:
        response_data.update({
            'verification_token': link_token.token,
            'verification_link': _verification_link(link_token.token),
            'verification_otp': verification_otp,
            'requires_email_verification': True,
        })
    return Response(response_data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_leaders(request):
    _require_role(request, 'admin')
    results = []
    for leader in User.objects.filter(role='leader'):
        group = Group.objects.filter(pk=leader.group_id).first() if leader.group_id else None
        member_count = Member.objects.filter(
            group_id=leader.group_id,
            status='Active',
        ).count() if leader.group_id else 0
        results.append({
            'id': leader.id,
            'name': leader.name,
            'username': leader.username,
            'email': leader.email,
            'phone': leader.phone,
            'is_active': leader.is_active,
            'group_id': leader.group_id,
            'group_name': group.name if group else None,
            'member_count': member_count,
            'savings': group.total_savings if group else 0,
        })
    return Response(results)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_users(request):
    _require_role(request, 'admin')
    role = request.query_params.get('role')
    queryset = User.objects.all()
    if role:
        queryset = queryset.filter(role=role)
    results = []
    for user in queryset:
        group = Group.objects.filter(pk=user.group_id).first() if user.group_id else None
        member = Member.objects.filter(member_id=user.member_id).first() if user.role == 'member' else None
        results.append({
            'id': user.id,
            'name': user.name,
            'username': user.username,
            'email': user.email,
            'phone': user.phone,
            'role': user.role,
            'is_active': user.is_active,
            'group_id': user.group_id,
            'group_name': group.name if group else None,
            'member_id': user.member_id,
            'occupation': member.occupation if member else None,
            'total_savings': member.total_savings if member else None,
            'total_loans': member.total_loans if member else None,
            'status': member.status if member else None,
            'join_date': str(member.join_date) if member else None,
        })
    return Response(results)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated])
def delete_user(request, user_id):
    _require_role(request, 'admin')
    user = User.objects.filter(pk=user_id).first()
    if user is None:
        raise NotFound('User not found')
    try:
        with transaction.atomic():
            user.delete()
    except IntegrityError:
        return Response(
            {'detail': 'User has related records and cannot be deleted'},
            status=status.HTTP_409_CONFLICT,
        )
    return Response({'message': 'User deleted'})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def toggle_user_status(request, user_id):
    _require_role(request, 'admin')
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=user_id).first()
        if user is None:
            raise NotFound('User not found')
        user.is_active = not user.is_active
        user.save(update_fields=['is_active'])
    return Response({'is_active': user.is_active})


@api_view(['GET'])
def check_users(request):
    return Response([{
        'username': user.username,
        'name': user.name,
        'role': user.role,
        'group_id': user.group_id,
        'active': user.is_active,
    } for user in User.objects.all()])


@api_view(['POST'])
def request_password_reset(request):
    data = _validated(PasswordResetRequestSerializer, request.data)
    email = data['email'].strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if user is not None:
        otp = _random_string(6, string.digits)
        with transaction.atomic():
            _create_auth_token(
                user,
                'password_reset',
                otp=otp,
                email=user.email,
                expires_at=datetime.utcnow() + timedelta(minutes=15),
            )
            html_body = (
                f'<p>Hello {escape(user.name)},</p>'
                f'<p>Use this OTP to reset your password: <strong>{otp}</strong></p>'
                '<p>This code will expire in 15 minutes.</p>'
            )
            transaction.on_commit(
                lambda: _send_email(
                    user.email,
                    'Smart Bachatgat Password Reset',
                    f'Use this OTP to reset your password: {otp}',
                    html_body,
                ),
                robust=True,
            )
    return Response({'message': 'If this email exists, an OTP has been sent to your inbox.'})


def _find_otp(email, otp, token_type):
    return AuthToken.objects.select_for_update().filter(
        email__iexact=email,
        type=token_type,
        otp=otp,
        is_used=False,
        expires_at__gte=datetime.utcnow(),
    ).order_by('-created_at').first()


@api_view(['POST'])
def verify_otp(request):
    data = _validated(OTPVerifySerializer, request.data)
    with transaction.atomic():
        token = _find_otp(data['email'].strip().lower(), data['otp'].strip(), 'password_reset')
        if token is None:
            return Response(
                {'detail': 'Invalid or expired OTP. Please request a new one.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
    return Response({'message': 'OTP verified'})


@api_view(['POST'])
def reset_password(request):
    data = _validated(PasswordResetSerializer, request.data)
    email = data['email'].strip().lower()
    with transaction.atomic():
        token = _find_otp(email, data['otp'].strip(), 'password_reset')
        if token is None:
            return Response(
                {'detail': 'Invalid or expired OTP. Please request a new one.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = User.objects.select_for_update().filter(email__iexact=email).first()
        if user is None:
            raise NotFound('No account found for this email.')
        user.password = hash_password(data['new_password'])
        user.save(update_fields=['password'])
        token.is_used = True
        token.save(update_fields=['is_used'])
    return Response({'message': 'Password reset successful'})


def _complete_email_verification(token):
    with transaction.atomic():
        auth_token = AuthToken.objects.select_for_update().filter(
            token=token,
            type='email_verify',
            is_used=False,
            expires_at__gte=datetime.utcnow(),
        ).first()
        if auth_token is None:
            return None, 'Invalid or expired verification token.'
        user = User.objects.select_for_update().filter(pk=auth_token.user_id).first()
        if user is None:
            return None, 'User not found'
        user.email_verified = True
        user.save(update_fields=['email_verified'])
        AuthToken.objects.filter(
            user=user,
            type__in=('email_verify', 'email_verify_otp'),
            is_used=False,
        ).update(is_used=True)
    return user, None


@api_view(['POST'])
def verify_email(request):
    token = request.query_params.get('token') or request.data.get('token')
    if not token:
        return Response(
            {'detail': 'Verification token is required.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user, error = _complete_email_verification(token)
    if error == 'User not found':
        raise NotFound(error)
    if error:
        return Response({'detail': error}, status=status.HTTP_400_BAD_REQUEST)
    return Response({'message': 'Email verified successfully'})


@api_view(['POST'])
def verify_email_otp(request):
    data = _validated(OTPVerifySerializer, request.data)
    with transaction.atomic():
        token = _find_otp(
            data['email'].strip().lower(),
            data['otp'].strip(),
            'email_verify_otp',
        )
        if token is None:
            return Response(
                {'detail': 'Invalid or expired verification OTP.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = User.objects.select_for_update().filter(pk=token.user_id).first()
        if user is None:
            raise NotFound('User not found')
        user.email_verified = True
        user.save(update_fields=['email_verified'])
        AuthToken.objects.filter(
            user=user,
            type__in=('email_verify', 'email_verify_otp'),
            is_used=False,
        ).update(is_used=True)
    return Response({'message': 'Email verified successfully'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_profile(request):
    user = request.user
    member = None
    if user.member_id:
        member = Member.objects.filter(member_id=user.member_id).first()
    if member is None:
        member = Member.objects.filter(
            group_id=user.group_id,
            name=user.name,
        ).first()
    if member is None:
        return Response({
            'name': user.name,
            'group_id': user.group_id,
            'leader_id': None,
            'leader_name': None,
            'group_name': None,
            'total_savings': 0,
            'total_loans': 0,
            'status': 'Active',
        })

    group = Group.objects.filter(pk=member.group_id).first()
    leader = User.objects.filter(pk=member.leader_id).first() if member.leader_id else None
    return Response({
        'id': member.id,
        'member_id': member.member_id,
        'name': member.name,
        'phone': member.phone,
        'email': member.email,
        'address': member.address,
        'group_id': member.group_id,
        'group_name': group.name if group else None,
        'leader_id': member.leader_id,
        'leader_name': leader.name if leader else None,
        'total_savings': member.total_savings,
        'total_loans': member.total_loans,
        'status': member.status,
        'join_date': str(member.join_date),
        'created_at': str(member.created_at),
    })
