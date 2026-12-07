from django.db import transaction
from django.db.models.functions import Now
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.api_utils import require_role, validate_payload
from core.models import Member, User
from core.utils import _send_email, find_member_for_user
from operations.models import Notification
from .models import Scheme, SchemeApplication
from .serializers import SchemeStatusPayloadSerializer


SAMPLE_SCHEMES = [
    {
        'name': 'PM Mahila Shakti Yojana',
        'category': 'Women Empowerment',
        'description': 'Empowers women through self-help groups with financial support and skill training.',
        'benefits': 'Up to ₹50,000 grant + skill training',
        'eligibility': 'Women aged 18-60, SHG member',
        'documents': 'Aadhaar, Bank Passbook, SHG Certificate',
        'process': 'Apply through SHG leader → Leader submits to bank',
    },
    {
        'name': 'Mudra Loan - Shishu',
        'category': 'Business Loan',
        'description': 'Micro loans for small businesses and startups under Pradhan Mantri Mudra Yojana.',
        'benefits': 'Loan up to ₹50,000 at low interest',
        'eligibility': 'Any citizen with small business idea',
        'documents': 'Aadhaar, PAN, Business Plan',
        'process': 'Apply at nearest bank or NBFC',
    },
    {
        'name': 'Kisan Credit Card',
        'category': 'Agriculture',
        'description': 'Short-term credit for agricultural needs including crop cultivation and post-harvest expenses.',
        'benefits': 'Credit up to ₹3 lakh, flexible repayment',
        'eligibility': 'Farmers, tenant farmers, SHG members',
        'documents': 'Land documents, Aadhaar, Bank account',
        'process': 'Apply at cooperative or commercial bank',
    },
    {
        'name': 'National Scholarship Portal',
        'category': 'Education',
        'description': 'Scholarships for meritorious students from economically weaker sections.',
        'benefits': '₹1,000 to ₹10,000 per month',
        'eligibility': 'Students scoring >50%, income below ₹6L',
        'documents': 'Marksheet, Income certificate, Aadhaar',
        'process': 'Register on scholarships.gov.in',
    },
    {
        'name': 'Startup India Seed Fund',
        'category': 'Startup Support',
        'description': 'Financial support for early-stage startups for proof of concept and prototype development.',
        'benefits': 'Up to ₹20 lakh seed funding',
        'eligibility': 'DPIIT recognized startups < 2 years old',
        'documents': 'Incorporation docs, Business plan',
        'process': 'Apply on startupindia.gov.in',
    },
    {
        'name': 'PM Jeevan Jyoti Bima Yojana',
        'category': 'Savings & Insurance',
        'description': 'Life insurance scheme covering death due to any reason.',
        'benefits': '₹2 lakh life cover at ₹436/year premium',
        'eligibility': 'Age 18-50, bank account holder',
        'documents': 'Aadhaar, Bank account',
        'process': 'Apply through bank or post office',
    },
    {
        'name': 'PM Awas Yojana - Gramin',
        'category': 'Government Welfare',
        'description': 'Housing for all rural poor — financial assistance for house construction.',
        'benefits': '₹1.2 lakh to ₹1.5 lakh grant',
        'eligibility': 'Rural BPL families without pucca house',
        'documents': 'Aadhaar, Ration card, Land proof',
        'process': 'Apply through Gram Panchayat',
    },
    {
        'name': 'Mahila Udyam Nidhi',
        'category': 'Women Empowerment',
        'description': 'Special scheme for women entrepreneurs to start or expand small industries.',
        'benefits': 'Loan up to ₹10 lakh at subsidized rate',
        'eligibility': 'Women entrepreneurs, SHG members',
        'documents': 'Business proof, Aadhaar, SHG certificate',
        'process': 'Apply through SIDBI or commercial banks',
    },
]


def seed_schemes():
    with transaction.atomic():
        if not Scheme.objects.exists():
            Scheme.objects.bulk_create([
                Scheme(**scheme, is_active=True)
                for scheme in SAMPLE_SCHEMES
            ])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_schemes(request):
    seed_schemes()
    schemes = Scheme.objects.filter(is_active=True)
    category = request.query_params.get('category')
    search = request.query_params.get('search')
    if category and category != 'All':
        schemes = schemes.filter(category=category)
    if search:
        schemes = schemes.filter(name__icontains=search)
    return Response(list(schemes.values()))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_categories(request):
    seed_schemes()
    categories = Scheme.objects.values_list('category', flat=True).distinct()
    return Response(['All', *categories])


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def apply_scheme(request, scheme_id):
    with transaction.atomic():
        scheme = Scheme.objects.select_for_update().filter(pk=scheme_id).first()
        if scheme is None:
            raise NotFound('Scheme not found')
        member = find_member_for_user(request.user, lock=True)
        if member is None:
            raise NotFound('Member profile not found')
        if SchemeApplication.objects.filter(
            scheme_id=scheme_id,
            member_id=member.id,
        ).exists():
            return Response(
                {'detail': 'Already applied for this scheme'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        SchemeApplication.objects.create(
            scheme=scheme,
            member=member,
            user_id=request.user.id,
            status='Pending',
        )
    return Response({'message': 'Applied successfully!', 'status': 'Pending'})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_applications(request):
    member = find_member_for_user(request.user)
    if member is None:
        return Response([])

    applications = SchemeApplication.objects.filter(member_id=member.id).values(
        'id',
        'scheme_id',
        'status',
        'applied_at',
    )
    result = []
    for application in applications:
        scheme = Scheme.objects.filter(pk=application['scheme_id']).first()
        result.append({
            'id': application['id'],
            'scheme_name': scheme.name if scheme else '—',
            'category': scheme.category if scheme else '—',
            'status': application['status'],
            'applied_at': str(application['applied_at']),
        })
    return Response(result)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_applications(request):
    require_role(request, 'admin', 'leader')
    applications = SchemeApplication.objects.all()
    if request.user.role == 'leader':
        applications = applications.filter(member__group_id=request.user.group_id)

    result = []
    for application in applications.values('id', 'scheme_id', 'member_id', 'status', 'applied_at'):
        scheme = Scheme.objects.filter(pk=application['scheme_id']).first()
        member = Member.objects.filter(pk=application['member_id']).first()
        result.append({
            'id': application['id'],
            'scheme_name': scheme.name if scheme else '—',
            'category': scheme.category if scheme else '—',
            'member_name': member.name if member else '—',
            'status': application['status'],
            'applied_at': str(application['applied_at']),
        })
    return Response(result)


def _update_application_status(request, app_id):
    data, error = validate_payload(SchemeStatusPayloadSerializer, request.data)
    if error:
        return error

    with transaction.atomic():
        application = SchemeApplication.objects.select_for_update().filter(pk=app_id).first()
        if application is None:
            raise NotFound('Application not found')

        if request.user.role == 'leader':
            member = Member.objects.select_for_update().filter(pk=application.member_id).first()
            if member is None or member.group_id != request.user.group_id:
                raise PermissionDenied('Not authorized to update this application')
        elif request.user.role != 'admin':
            raise PermissionDenied('Access denied. Required role: admin, leader')

        application.status = data['status']
        fields = ['status', 'updated_at']
        application.updated_at = Now()
        if data.get('notes'):
            application.notes = data['notes']
            fields.append('notes')
        application.save(update_fields=fields)

        member = Member.objects.filter(pk=application.member_id).first()
        if member:
            user = User.objects.filter(member_id=member.member_id).first()
            scheme = Scheme.objects.filter(pk=application.scheme_id).first()
            title = f'Scheme Update: {scheme.name if scheme else "Application"}'
            message = f"Your application status changed to '{data['status']}'."
            if user:
                Notification.objects.create(
                    user=user,
                    group_id=member.group_id,
                    title=title,
                    message=message,
                    type='info',
                )
                if user.email:
                    body = (
                        f'<p>Hello {user.name},</p><p>Your application for '
                        f'{scheme.name if scheme else "the scheme"} is now '
                        f'"{data["status"]}".</p>'
                    )
                    transaction.on_commit(
                        lambda: _send_email(
                            user.email,
                            title,
                            body,
                            html_body=body,
                        ),
                        robust=True,
                    )
    return Response({'message': f"Status updated to {data['status']}"})


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_status(request, app_id):
    require_role(request, 'admin', 'leader')
    return _update_application_status(request, app_id)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def admin_update_status(request, app_id):
    require_role(request, 'admin', 'leader')
    return _update_application_status(request, app_id)
