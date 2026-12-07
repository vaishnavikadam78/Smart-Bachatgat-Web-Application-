from datetime import date, timedelta
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.hashers import make_password
from django.test import SimpleTestCase
from django.urls import Resolver404, resolve
from passlib.hash import bcrypt, pbkdf2_sha256
from rest_framework.test import APIClient

from .api_utils import validate_payload
from .passwords import hash_password, verify_password
from finance.loan_utils import calculate_fine_amount
from finance.serializers import PaymentCreatePayloadSerializer
from groups.serializers import SchemeStatusPayloadSerializer
from operations.serializers import GroupReminderPayloadSerializer


class LegacyPasswordVerificationTests(SimpleTestCase):
    def test_supported_password_formats(self):
        password = 'legacy-test-password'
        encoded_passwords = (
            hash_password(password),
            bcrypt.hash(password),
            pbkdf2_sha256.hash(password),
            make_password(password),
            password,
        )

        for encoded in encoded_passwords:
            with self.subTest(encoded=encoded[:12]):
                self.assertTrue(verify_password(password, encoded))
                self.assertFalse(verify_password('incorrect-password', encoded))


class ModelOwnershipTests(SimpleTestCase):
    models_and_tables = {
        'core.Group': 'groups',
        'core.Member': 'members',
        'core.User': 'users',
        'accounts.AuthToken': 'auth_tokens',
        'groups.Gallery': 'gallery',
        'groups.InviteCode': 'invite_codes',
        'groups.Meeting': 'meetings',
        'groups.Scheme': 'schemes',
        'groups.SchemeApplication': 'scheme_applications',
        'finance.Deposit': 'deposits',
        'finance.Loan': 'loans',
        'finance.Payment': 'payments',
        'finance.Repayment': 'repayments',
        'operations.AuditLog': 'audit_logs',
        'operations.Notification': 'notifications',
        'operations.Report': 'reports',
    }
    foreign_keys = {
        'core.Group': {'leader': 'core.User'},
        'core.Member': {'group': 'core.Group'},
        'core.User': {'group': 'core.Group'},
        'accounts.AuthToken': {'user': 'core.User'},
        'groups.Gallery': {
            'group': 'core.Group',
            'meeting': 'groups.Meeting',
            'uploaded_by': 'core.User',
        },
        'groups.InviteCode': {'group': 'core.Group', 'leader': 'core.User'},
        'groups.Meeting': {'group': 'core.Group', 'scheduled_by': 'core.User'},
        'groups.Scheme': {},
        'groups.SchemeApplication': {
            'scheme': 'groups.Scheme',
            'member': 'core.Member',
            'user': 'core.User',
        },
        'finance.Deposit': {
            'member': 'core.Member',
            'group': 'core.Group',
            'recorded_by': 'core.User',
        },
        'finance.Loan': {
            'member': 'core.Member',
            'group': 'core.Group',
            'approved_by': 'core.User',
        },
        'finance.Payment': {'member': 'core.Member', 'group': 'core.Group'},
        'finance.Repayment': {
            'loan': 'finance.Loan',
            'member': 'core.Member',
            'recorded_by': 'core.User',
        },
        'operations.AuditLog': {'user': 'core.User'},
        'operations.Notification': {'user': 'core.User', 'group': 'core.Group'},
        'operations.Report': {'group': 'core.Group', 'generated_by': 'core.User'},
    }

    def test_domain_models_keep_the_legacy_tables_unmanaged(self):
        for label, table in self.models_and_tables.items():
            with self.subTest(model=label):
                model = apps.get_model(label)
                self.assertEqual(model._meta.db_table, table)
                self.assertFalse(model._meta.managed)
                foreign_keys = {
                    field.name: field.remote_field.model._meta.label
                    for field in model._meta.fields
                    if field.many_to_one
                }
                self.assertEqual(foreign_keys, self.foreign_keys[label])


class AuthRouteTests(SimpleTestCase):
    def test_login_route_is_slashless_and_post_only(self):
        self.assertEqual(resolve('/auth/login').url_name, 'auth-login')
        with self.assertRaises(Resolver404):
            resolve('/auth/login/')

        response = APIClient().put('/auth/login')
        self.assertEqual(response.status_code, 405)


class BatchOneRouteTests(SimpleTestCase):
    def test_batch_one_paths_match_the_legacy_slashes(self):
        routes = {
            '/groups/': 'groups-list-create',
            '/groups/available/for-leader': 'groups-available-for-leader',
            '/groups/12': 'groups-detail',
            '/members/group/12': 'members-by-group',
            '/members/my-group': 'members-my-group',
            '/members/all': 'members-all',
            '/members/': 'members-create',
            '/members/my-profile': 'member-my-profile',
            '/members/approve/alice': 'members-approve',
            '/members/12': 'members-detail',
            '/meetings/group/12': 'meetings-by-group',
            '/meetings/all': 'meetings-all',
            '/meetings/upcoming-alerts': 'meetings-upcoming-alerts',
            '/meetings/': 'meetings-create',
            '/meetings/12/attendance': 'meetings-attendance',
            '/meetings/12': 'meetings-delete',
            '/deposits/group/12': 'deposits-by-group',
            '/deposits/my-savings': 'deposits-my-savings',
            '/deposits/my-deposits': 'deposits-my-deposits',
            '/deposits/': 'deposits-create',
            '/deposits/12': 'deposits-delete',
        }
        for path, expected_name in routes.items():
            with self.subTest(path=path):
                self.assertEqual(resolve(path).url_name, expected_name)

        for path in ('/groups', '/members', '/meetings', '/deposits'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)

    def test_batch_one_http_methods_match_the_legacy_routes(self):
        routes = {
            '/groups/': {'GET', 'POST'},
            '/groups/available/for-leader': {'GET'},
            '/groups/12': {'GET', 'PUT', 'DELETE'},
            '/members/group/12': {'GET'},
            '/members/my-group': {'GET'},
            '/members/all': {'GET'},
            '/members/': {'POST'},
            '/members/my-profile': {'GET'},
            '/members/approve/alice': {'POST'},
            '/members/12': {'GET', 'DELETE'},
            '/meetings/group/12': {'GET'},
            '/meetings/all': {'GET'},
            '/meetings/upcoming-alerts': {'GET'},
            '/meetings/': {'POST'},
            '/meetings/12/attendance': {'PUT'},
            '/meetings/12': {'DELETE'},
            '/deposits/group/12': {'GET'},
            '/deposits/my-savings': {'GET'},
            '/deposits/my-deposits': {'GET'},
            '/deposits/': {'POST'},
            '/deposits/12': {'DELETE'},
        }
        for path, expected_methods in routes.items():
            with self.subTest(path=path):
                view = resolve(path).func
                methods = set(view.cls.http_method_names) & {
                    'get', 'post', 'put', 'patch', 'delete',
                }
                self.assertEqual({method.upper() for method in methods}, expected_methods)


class BatchTwoRouteTests(SimpleTestCase):
    def test_batch_two_paths_and_http_methods_match_the_legacy_routes(self):
        routes = {
            '/loans/group/12': ('loans-by-group', {'GET'}),
            '/loans/': ('loans-list-create', {'GET', 'POST'}),
            '/loans/apply': ('loans-apply', {'POST'}),
            '/loans/my-loans': ('loans-my-loans', {'GET'}),
            '/loans/12/approve': ('loans-approve', {'PATCH'}),
            '/loans/12/reject': ('loans-reject', {'PATCH'}),
            '/loans/overdue': ('loans-overdue', {'GET'}),
            '/loans/overdue/summary': ('loans-overdue-summary', {'GET'}),
            '/loans/overdue/list': ('loans-overdue-list', {'GET'}),
            '/loans/12/details': ('loans-details', {'GET'}),
            '/loans/12/mark-default': ('loans-mark-default', {'POST'}),
            '/loans/member/12/overdue': ('loans-member-overdue', {'GET'}),
            '/loans/12': ('loans-detail', {'GET'}),
            '/repayments/': ('repayments-create', {'POST'}),
            '/repayments/loan/12': ('repayments-by-loan', {'GET'}),
            '/repayments/my-repayments': ('repayments-mine', {'GET'}),
            '/reports/mis/12': ('reports-mis', {'GET'}),
            '/reports/pdf/member': ('reports-member-pdf', {'GET'}),
            '/reports/pdf/group/12': ('reports-group-pdf', {'GET'}),
            '/dashboard/admin': ('dashboard-admin', {'GET'}),
            '/dashboard/leader/12': ('dashboard-leader', {'GET'}),
            '/dashboard/member': ('dashboard-member', {'GET'}),
        }
        for path, (expected_name, expected_methods) in routes.items():
            with self.subTest(path=path):
                view = resolve(path)
                self.assertEqual(view.url_name, expected_name)
                methods = set(view.func.cls.http_method_names) & {
                    'get', 'post', 'put', 'patch', 'delete',
                }
                self.assertEqual({method.upper() for method in methods}, expected_methods)

        for path in ('/loans', '/repayments'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)


class LoanFineCalculationTests(SimpleTestCase):
    def test_overdue_status_thresholds_and_fine_cap(self):
        today = date.today()
        loan = SimpleNamespace(
            due_date=today - timedelta(days=15),
            status='Active',
            amount=1000,
        )
        self.assertEqual(calculate_fine_amount(loan, today), (15, 7.5, 'Overdue'))

        loan.due_date = today - timedelta(days=16)
        self.assertEqual(calculate_fine_amount(loan, today), (16, 8.0, 'Default'))

        loan.due_date = today - timedelta(days=31)
        self.assertEqual(calculate_fine_amount(loan, today), (31, 15.5, 'Severely Overdue'))

        loan.amount = 10
        self.assertEqual(calculate_fine_amount(loan, today), (31, 2.0, 'Severely Overdue'))


class BatchThreeRouteTests(SimpleTestCase):
    def test_batch_three_paths_and_http_methods_match_the_legacy_mounts(self):
        routes = {
            '/': ('root', {'GET'}),
            '/health': ('health', {'GET'}),
            '/schemes/': ('schemes-list', {'GET'}),
            '/schemes/categories': ('schemes-categories', {'GET'}),
            '/schemes/12/apply': ('schemes-apply', {'POST'}),
            '/schemes/my-applications': ('schemes-my-applications', {'GET'}),
            '/schemes/admin/applications': ('schemes-admin-applications', {'GET'}),
            '/schemes/12/status': ('schemes-update-status', {'PATCH'}),
            '/schemes/admin/applications/12/status': ('schemes-admin-update-status', {'PATCH'}),
            '/payments/initiate': ('payments-initiate', {'POST'}),
            '/payments/my-payments': ('payments-mine', {'GET'}),
            '/payments/group/12': ('payments-by-group', {'GET'}),
            '/payments/12/verify': ('payments-verify', {'PATCH'}),
            '/notifications/group-reminder': ('notifications-group-reminder', {'POST'}),
            '/notifications/run-scheduler': ('notifications-run-scheduler', {'POST'}),
            '/notifications/mode': ('notifications-mode', {'GET'}),
            '/notifications/my': ('notifications-mine', {'GET'}),
            '/notifications/unread-count': ('notifications-unread-count', {'GET'}),
            '/notifications/mark-read/12': ('notifications-mark-read', {'PATCH'}),
            '/notifications/mark-all-read': ('notifications-mark-all-read', {'PATCH'}),
            '/notifications/check-meeting-alerts': ('notifications-meeting-alerts', {'GET'}),
            '/admin/reset/all-data': ('admin-reset-all-data', {'POST'}),
            '/admin/reset/member-data': ('admin-reset-member-data', {'POST'}),
            '/admin/reset/loans': ('admin-reset-loans', {'POST'}),
            '/admin/reset/transactions': ('admin-reset-transactions', {'POST'}),
            '/admin/stats': ('admin-stats', {'GET'}),
            '/admin/members': ('admin-members', {'GET'}),
            '/admin/leaders': ('admin-leaders', {'GET'}),
            '/admin/groups-detailed': ('admin-groups-detailed', {'GET'}),
        }
        for path, (expected_name, expected_methods) in routes.items():
            with self.subTest(path=path):
                view = resolve(path)
                self.assertEqual(view.url_name, expected_name)
                methods = set(view.func.cls.http_method_names) & {
                    'get', 'post', 'put', 'patch', 'delete',
                } if hasattr(view.func, 'cls') else {'get'}
                self.assertEqual({method.upper() for method in methods}, expected_methods)

        for path in ('/schemes', '/payments/initiate/', '/notifications/my/'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve(path)
        self.assertNotEqual(resolve('/admin/stats/').url_name, 'admin-stats')


class BatchThreeValidationTests(SimpleTestCase):
    def test_batch_three_payloads_keep_fastapi_422_validation_responses(self):
        serializers_to_check = (
            PaymentCreatePayloadSerializer,
            SchemeStatusPayloadSerializer,
            GroupReminderPayloadSerializer,
        )
        for serializer_class in serializers_to_check:
            with self.subTest(serializer=serializer_class.__name__):
                _, error = validate_payload(serializer_class, {})
                self.assertEqual(error.status_code, 422)
                self.assertIn('detail', error.data)
