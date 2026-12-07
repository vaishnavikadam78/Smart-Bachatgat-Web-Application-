import io
import os
from pathlib import Path

from django.http import HttpResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from core.api_utils import require_role
from core.models import Group, Member
from finance.models import Deposit, Loan


_PDF_NORMAL = 'SmartBachatgat'
_PDF_BOLD = 'SmartBachatgat-Bold'


def _pdf_font_names():
    registered = set(pdfmetrics.getRegisteredFontNames())
    if _PDF_NORMAL in registered and _PDF_BOLD in registered:
        return _PDF_NORMAL, _PDF_BOLD, True

    windows_fonts = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    candidates = (
        (windows_fonts / 'arial.ttf', windows_fonts / 'arialbd.ttf'),
        (windows_fonts / 'Nirmala.ttf', windows_fonts / 'NirmalaB.ttf'),
        (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
         Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf')),
    )
    for regular, bold in candidates:
        if regular.is_file() and bold.is_file():
            pdfmetrics.registerFont(TTFont(_PDF_NORMAL, str(regular)))
            pdfmetrics.registerFont(TTFont(_PDF_BOLD, str(bold)))
            return _PDF_NORMAL, _PDF_BOLD, True
    return 'Helvetica', 'Helvetica-Bold', False


def _draw_text(pdf, x, y, text, font, size, rupee_supported):
    value = str(text or '')
    if not rupee_supported:
        value = value.replace('₹', 'INR ')
    pdf.setFont(font, size)
    pdf.drawString(x, y, value)


def _draw_pdf_table_row(pdf, x_positions, y, row_values, font_size=9, bold=False):
    normal_font, bold_font, supports_rupee = _pdf_font_names()
    font = bold_font if bold else normal_font
    for x, value in zip(x_positions, row_values):
        _draw_text(pdf, x, y, value, font, font_size, supports_rupee)


def _attachment_response(buffer, media_type, filename):
    response = HttpResponse(buffer.getvalue(), content_type=media_type)
    response['Content-Disposition'] = f'attachment; filename={filename}'
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def generate_mis(request, group_id):
    require_role(request, 'admin', 'leader')
    if request.user.role == 'leader' and request.user.group_id != group_id:
        raise PermissionDenied('Access denied for this group.')

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'MIS Report'
    group = Group.objects.filter(pk=group_id).first()

    worksheet.merge_cells('A1:F1')
    worksheet['A1'] = f'MIS Report — {group.name if group else "Group"}'
    worksheet['A1'].font = Font(bold=True, size=14, color='FFFFFF')
    worksheet['A1'].fill = PatternFill('solid', fgColor='16a34a')
    worksheet['A1'].alignment = Alignment(horizontal='center')
    worksheet.append([])
    worksheet.append([
        '#', 'Member ID', 'Name', 'Phone',
        'Total Savings (₹)', 'Total Loans (₹)',
    ])
    for cell in worksheet[worksheet.max_row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill('solid', fgColor='dcfce7')

    members = Member.objects.filter(group_id=group_id)
    for index, member in enumerate(members, 1):
        worksheet.append([
            index, member.member_id, member.name, member.phone,
            member.total_savings, member.total_loans,
        ])

    worksheet.append([])
    worksheet.append(['Loan ID', 'Member', 'Amount (₹)', 'Paid (₹)', 'Balance (₹)', 'Status'])
    for cell in worksheet[worksheet.max_row]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill('solid', fgColor='dcfce7')

    loans = Loan.objects.filter(group_id=group_id).select_related('member')
    for loan in loans:
        worksheet.append([
            loan.loan_id,
            loan.member.name if loan.member_id else '-',
            loan.amount,
            loan.amount_paid,
            loan.balance,
            loan.status,
        ])

    for column_index, column in enumerate(worksheet.columns, 1):
        max_length = max((len(str(cell.value or '')) for cell in column), default=10)
        worksheet.column_dimensions[get_column_letter(column_index)].width = max_length + 4

    stream = io.BytesIO()
    workbook.save(stream)
    return _attachment_response(
        stream,
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        f'MIS_Group_{group_id}.xlsx',
    )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def generate_member_pdf(request):
    if request.user.role != 'member':
        raise PermissionDenied('Only members can download their report.')
    member = Member.objects.filter(member_id=request.user.member_id).first()
    if member is None:
        raise NotFound('Member record not found.')

    group = Group.objects.filter(pk=member.group_id).first()
    deposits = list(
        Deposit.objects.filter(member_id=member.id).order_by('-created_at')
    )
    loans = list(Loan.objects.filter(member_id=member.id).order_by('-created_at'))

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    margin = 2 * cm
    y = height - margin
    normal_font, bold_font, supports_rupee = _pdf_font_names()

    _draw_text(pdf, margin, y, 'Smart Bachatgat Member Report', bold_font, 16, supports_rupee)
    y -= 1 * cm
    _draw_text(pdf, margin, y, f'Name: {member.name}', normal_font, 10, supports_rupee)
    _draw_text(pdf, margin + 9 * cm, y, f'Member ID: {member.member_id}', normal_font, 10, supports_rupee)
    y -= 0.5 * cm
    _draw_text(pdf, margin, y, f'Group: {group.name if group else "N/A"}', normal_font, 10, supports_rupee)
    _draw_text(pdf, margin + 9 * cm, y, f'Phone: {member.phone or "N/A"}', normal_font, 10, supports_rupee)
    y -= 0.5 * cm
    _draw_text(
        pdf, margin, y, f'Total Savings: ₹{(member.total_savings or 0):.2f}',
        normal_font, 10, supports_rupee,
    )
    _draw_text(
        pdf, margin + 9 * cm, y, f'Total Loans: ₹{(member.total_loans or 0):.2f}',
        normal_font, 10, supports_rupee,
    )
    y -= 1 * cm

    _draw_text(pdf, margin, y, 'Recent Transactions', bold_font, 12, supports_rupee)
    y -= 0.6 * cm
    headers = ['Date', 'Type', 'Amount (₹)', 'Status / Note']
    x_positions = [margin, margin + 4.5 * cm, margin + 9 * cm, margin + 12 * cm]
    _draw_pdf_table_row(pdf, x_positions, y, headers, font_size=10, bold=True)
    y -= 0.4 * cm
    pdf.line(margin, y + 3, width - margin, y + 3)
    y -= 0.4 * cm

    if not deposits and not loans:
        _draw_text(pdf, margin, y, 'No transactions available.', normal_font, 10, supports_rupee)
        y -= 0.5 * cm

    for record, label in (
        [(deposit, 'Savings') for deposit in deposits]
        + [(loan, 'Loan') for loan in loans]
    ):
        if y < margin + 2 * cm:
            pdf.showPage()
            y = height - margin
        record_date = getattr(record, 'date', None) or getattr(record, 'created_at', None)
        date_text = str(record_date).split('T')[0] if record_date else '-'
        amount = f'₹{record.amount:.2f}' if hasattr(record, 'amount') else '-'
        note = record.description if isinstance(record, Deposit) else (record.status or '')
        _draw_pdf_table_row(pdf, x_positions, y, [date_text, label, amount, note], font_size=9)
        y -= 0.4 * cm

    pdf.save()
    return _attachment_response(buffer, 'application/pdf', f'member_report_{member.member_id}.pdf')


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def generate_group_pdf(request, group_id):
    require_role(request, 'admin', 'leader')
    if request.user.role == 'leader' and request.user.group_id != group_id:
        raise PermissionDenied('Access denied for this group.')
    group = Group.objects.filter(pk=group_id).first()
    if group is None:
        raise NotFound('Group not found.')

    members = list(Member.objects.filter(group_id=group_id))
    loans = list(Loan.objects.filter(group_id=group_id).select_related('member'))
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    margin = 2 * cm
    y = height - margin
    normal_font, bold_font, supports_rupee = _pdf_font_names()

    _draw_text(
        pdf, margin, y, f'Smart Bachatgat Group Report — {group.name}',
        bold_font, 16, supports_rupee,
    )
    y -= 1 * cm
    _draw_text(pdf, margin, y, f'Group ID: {group.group_id}', normal_font, 10, supports_rupee)
    _draw_text(
        pdf, margin + 9 * cm, y, f'Leader ID: {group.leader_id or "N/A"}',
        normal_font, 10, supports_rupee,
    )
    y -= 0.5 * cm
    _draw_text(
        pdf, margin, y, f'Total Savings: ₹{(group.total_savings or 0):.2f}',
        normal_font, 10, supports_rupee,
    )
    y -= 0.8 * cm

    _draw_text(pdf, margin, y, 'Members', bold_font, 12, supports_rupee)
    y -= 0.6 * cm
    member_headers = ['Member ID', 'Name', 'Phone', 'Savings', 'Loans', 'Status']
    x_positions = [
        margin, margin + 3.5 * cm, margin + 8.5 * cm,
        margin + 12 * cm, margin + 15.5 * cm, margin + 18.5 * cm,
    ]
    _draw_pdf_table_row(pdf, x_positions, y, member_headers, font_size=9, bold=True)
    y -= 0.4 * cm
    pdf.line(margin, y + 3, width - margin, y + 3)
    y -= 0.4 * cm

    for member in members:
        if y < margin + 2 * cm:
            pdf.showPage()
            y = height - margin
        _draw_pdf_table_row(pdf, x_positions, y, [
            member.member_id,
            member.name,
            member.phone or '-',
            f'₹{(member.total_savings or 0):.2f}',
            f'₹{(member.total_loans or 0):.2f}',
            member.status,
        ])
        y -= 0.35 * cm

    y -= 0.6 * cm
    _draw_text(pdf, margin, y, 'Loans', bold_font, 12, supports_rupee)
    y -= 0.6 * cm
    loan_headers = ['Loan ID', 'Member', 'Amount', 'Paid', 'Balance', 'Status']
    _draw_pdf_table_row(pdf, x_positions, y, loan_headers, font_size=9, bold=True)
    y -= 0.4 * cm
    pdf.line(margin, y + 3, width - margin, y + 3)
    y -= 0.4 * cm

    for loan in loans:
        if y < margin + 2 * cm:
            pdf.showPage()
            y = height - margin
        member_name = loan.member.name if loan.member_id else '-'
        _draw_pdf_table_row(pdf, x_positions, y, [
            loan.loan_id,
            member_name,
            f'₹{loan.amount:.2f}',
            f'₹{(loan.amount_paid or 0):.2f}',
            f'₹{loan.balance:.2f}',
            loan.status,
        ])
        y -= 0.35 * cm

    pdf.save()
    return _attachment_response(buffer, 'application/pdf', f'group_report_{group_id}.pdf')
