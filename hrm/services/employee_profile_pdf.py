"""
hrm/services/employee_profile_pdf.py

Generates a complete, multi-page, client-ready A4 Employee / Security Guard Profile PDF:
  - Page 1+: Executive Profile Dossier (tenant letterhead, portrait photo, essential
    client-facing info, deployment record, verification checklist, training history,
    optional references & next of kin, signature block).
  - Annex Pages (Images): Every uploaded image document / training certificate rendered
    on its own full-page A4 sheet.
  - Annex Pages (PDFs): Every uploaded PDF document gets a clean Annex Cover Sheet
    followed by ALL pages of the original PDF merged directly into the output PDF.

Uses xhtml2pdf + pypdf (both already installed in requirements.txt).
"""
import html as html_lib
import io
import logging
import os
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings

logger = logging.getLogger(__name__)

CITY_LABELS = {
    'KHI': 'Karachi (KHI)',
    'LHR': 'Lahore (LHR)',
    'ISB': 'Islamabad (ISB)',
    'RAW': 'Rawalpindi (RAW)',
    'MUL': 'Multan (MUL)',
    'FSD': 'Faisalabad (FSD)',
    'PEW': 'Peshawar (PEW)',
    'QTA': 'Quetta (QTA)',
}

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp'}
PDF_EXTS = {'.pdf'}


def _esc(val: Any) -> str:
    return html_lib.escape(str(val or ''))


def _fmt_date(val: Any) -> str:
    if not val:
        return '—'
    try:
        if isinstance(val, datetime):
            d = val.date()
        elif isinstance(val, date):
            d = val
        else:
            d = date.fromisoformat(str(val)[:10])
        return d.strftime('%d %b %Y')
    except Exception:
        return str(val)[:10] or '—'


def _compute_age(dob: Any) -> Optional[str]:
    if not dob:
        return None
    try:
        d = dob if isinstance(dob, date) else date.fromisoformat(str(dob)[:10])
        today = date.today()
        age = today.year - d.year - ((today.month, today.day) < (d.month, d.day))
        return f"{age} yrs" if 0 <= age < 120 else None
    except Exception:
        return None


def _annex_label(idx: int) -> str:
    n = idx
    out = ''
    while n >= 0:
        out = chr((n % 26) + 65) + out
        n = (n // 26) - 1
    return f"ANNEX {out}"


def _status_colors(status_val: str) -> Tuple[str, str, str]:
    key = (status_val or 'PENDING').upper()
    if key in ('ACTIVE', 'VERIFIED', 'COMPLETED'):
        return ('#ecfdf5', '#047857', '#a7f3d0')
    if key in ('UPLOADED', 'IN_PROGRESS'):
        return ('#eff6ff', '#1d4ed8', '#bfdbfe')
    if key in ('PENDING',):
        return ('#fffbeb', '#b45309', '#fde68a')
    if key in ('OSL', 'OSL_CONFIRMED', 'SUSPENDED', 'TERMINATED', 'REJECTED', 'EXPIRED'):
        return ('#fef2f2', '#b91c1c', '#fecaca')
    return ('#f1f5f9', '#475569', '#cbd5e1')


def _safe_media_path(file_field) -> Optional[str]:
    """Resolve a Django FileField to an absolute path strictly inside MEDIA_ROOT."""
    if not file_field or not getattr(file_field, 'name', ''):
        return None
    try:
        media_root = os.path.realpath(str(settings.MEDIA_ROOT))
        raw_path = file_field.path
        real_path = os.path.realpath(raw_path)
        if not real_path.startswith(media_root + os.sep) and real_path != media_root:
            return None
        if os.path.isfile(real_path):
            return real_path
    except Exception:
        pass
    try:
        media_root = os.path.realpath(str(settings.MEDIA_ROOT))
        candidate = os.path.realpath(os.path.join(media_root, str(file_field.name).lstrip('/\\')))
        if (candidate.startswith(media_root + os.sep)) and os.path.isfile(candidate):
            return candidate
    except Exception:
        pass
    return None


def _image_to_data_uri(file_path: Optional[str]) -> Optional[str]:
    """Convert a local image file to a base64 PNG/JPEG data URI safe for xhtml2pdf."""
    if not file_path or not os.path.isfile(file_path):
        return None
    import base64
    ext = os.path.splitext(file_path)[1].lower()
    # Convert WEBP/GIF/BMP or normalize orientation using Pillow if available
    try:
        from PIL import Image, ImageOps
        with Image.open(file_path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ('RGB', 'L'):
                im = im.convert('RGB')
            # Keep crisp print quality while preventing huge multi-MB memory spikes
            im.thumbnail((1600, 2200), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format='JPEG', quality=88, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode('ascii')
            return f"data:image/jpeg;base64,{b64}"
    except Exception as exc:
        logger.debug("Pillow normalization skipped for %s: %s", file_path, exc)
    try:
        mime = 'image/png' if ext == '.png' else 'image/jpeg'
        with open(file_path, 'rb') as fh:
            b64 = base64.b64encode(fh.read()).decode('ascii')
        return f"data:{mime};base64,{b64}"
    except Exception:
        return None


def _resolve_branding(company) -> Dict[str, Any]:
    branding = {
        'company_name': company.name if company else 'Security Services',
        'logo_path': None,
        'logo_data_uri': None,
        'address': getattr(company, 'address', '') or '',
        'phone': getattr(company, 'phone', '') or '',
        'email': '',
        'website': '',
    }
    if not company:
        return branding
    try:
        from billing.services.invoice_template_service import get_company_branding_defaults
        b = get_company_branding_defaults(company)
        branding['company_name'] = b.get('company_name') or branding['company_name']
        branding['address'] = b.get('address') or branding['address']
        branding['phone'] = b.get('phone') or branding['phone']
        branding['email'] = b.get('email') or ''
        branding['website'] = b.get('website') or ''
    except Exception:
        pass
    logo_path = _safe_media_path(getattr(company, 'logo', None))
    if logo_path:
        branding['logo_path'] = logo_path
        branding['logo_data_uri'] = _image_to_data_uri(logo_path)
    return branding


def _html_to_pdf_bytes(html_str: str) -> bytes:
    from xhtml2pdf import pisa
    out = io.BytesIO()
    result = pisa.CreatePDF(
        src=io.BytesIO(html_str.encode('utf-8')),
        dest=out,
        encoding='utf-8',
    )
    if result.err:
        logger.warning("xhtml2pdf reported %s error(s) while rendering employee profile PDF.", result.err)
    return out.getvalue()


def _get_pdf_page_count(file_path: str) -> Optional[int]:
    try:
        try:
            from pypdf import PdfReader
        except ImportError:
            from PyPDF2 import PdfReader
        reader = PdfReader(file_path)
        return len(reader.pages)
    except Exception:
        return None


def _badge_html(label: str, status_key: str = 'ACTIVE') -> str:
    bg, color, border = _status_colors(status_key)
    return (
        f'<span style="background-color:{bg}; color:{color}; border:1px solid {border}; '
        f'padding:2px 6px; font-size:7.5px; font-weight:bold;">{_esc(label)}</span>'
    )


def _letterhead_html(branding: Dict[str, Any], title: str, official_code: str, gen_date: str, compact: bool = False) -> str:
    if branding.get('logo_data_uri'):
        h = '34px' if compact else '48px'
        logo_cell = f'<img src="{branding["logo_data_uri"]}" style="max-height:{h}; max-width:110px;" />'
    else:
        initials = ''.join(w[0].upper() for w in (branding['company_name'] or 'SC').split()[:2] if w) or 'SS'
        sz = '32px' if compact else '42px'
        fs = '12px' if compact else '15px'
        logo_cell = (
            f'<table cellpadding="0" cellspacing="0" style="width:{sz}; height:{sz}; background-color:#0f2a4a; color:#ffffff;">'
            f'<tr><td align="center" valign="middle" style="font-size:{fs}; font-weight:bold; color:#ffffff;">{_esc(initials)}</td></tr>'
            f'</table>'
        )

    contact_parts = [p for p in [
        f"Tel: {branding['phone']}" if branding.get('phone') else '',
        branding.get('email') or '',
        branding.get('website') or '',
    ] if p]
    sub_lines = ''
    if not compact:
        if branding.get('address'):
            sub_lines += f'<div style="font-size:8px; color:#475569; margin-top:2px;">{_esc(branding["address"])}</div>'
        if contact_parts:
            sub_lines += f'<div style="font-size:8px; color:#475569;">{_esc("  |  ".join(contact_parts))}</div>'

    border_px = '1.5px' if compact else '2.5px'
    name_fs = '12px' if compact else '15px'
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="border-bottom:{border_px} solid #0f2a4a; padding-bottom:6px; margin-bottom:10px;">
        <tr>
            <td width="52" valign="middle">{logo_cell}</td>
            <td valign="middle" style="padding-left:8px;">
                <div style="font-size:{name_fs}; font-weight:bold; color:#0f2a4a;">{_esc(branding['company_name'])}</div>
                {sub_lines}
            </td>
            <td width="215" align="right" valign="middle">
                <div style="background-color:#0f2a4a; color:#ffffff; padding:4px 8px; font-size:8.5px; font-weight:bold; text-align:center;">
                    {_esc(title.upper())}
                </div>
                <div style="font-size:7.5px; color:#475569; margin-top:3px;">
                    Code: <strong style="color:#0f172a;">{_esc(official_code)}</strong> | Date: <strong style="color:#0f172a;">{_esc(gen_date)}</strong>
                </div>
            </td>
        </tr>
    </table>
    """


def _section_bar(title: str, right_note: str = '') -> str:
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px; margin-bottom:4px; background-color:#f1f5f9; border-left:3.5px solid #0f2a4a; border-top:0.5px solid #cbd5e1; border-right:0.5px solid #cbd5e1; border-bottom:0.5px solid #94a3b8;">
        <tr>
            <td style="padding:4px 8px; font-size:8.5px; font-weight:bold; color:#0f2a4a;">{_esc(title.upper())}</td>
            <td align="right" style="padding:4px 8px; font-size:7.5px; font-weight:bold; color:#64748b;">{_esc(right_note)}</td>
        </tr>
    </table>
    """


def build_employee_profile_pdf(
    employee,
    *,
    client_safe: bool = True,
    include_photo: bool = True,
    include_deployments: bool = True,
    include_documents: bool = True,
    include_references: bool = False,
    include_next_of_kin: bool = False,
) -> Tuple[bytes, str]:
    """
    Build a complete multi-page PDF bytes buffer + clean download filename.
    Merges ALL pages of EVERY uploaded PDF document and renders EVERY uploaded
    image scan on its own A4 Annex sheet.
    """
    company = employee.company
    is_security = (str(getattr(company, 'business_type', '') or '').lower() == 'security')
    branding = _resolve_branding(company)

    full_name = (getattr(employee, 'full_name', '') or f"{employee.first_name or ''} {employee.last_name or ''}").strip() or 'Employee'
    official_code = (employee.previous_employee_code or employee.employee_code or '').strip() or '—'
    desig_name = employee.designation.name if getattr(employee, 'designation', None) else ('Security Guard' if is_security else 'Employee')
    dept_name = employee.department.name if getattr(employee, 'department', None) else ('Security Operations' if is_security else '—')
    city_label = CITY_LABELS.get(str(employee.city or '').upper(), employee.city or '—')
    bg_label = 'Ex-Army' if str(employee.background_type or '').upper() == 'EX_ARMY' else 'Civil'
    cls_label = 'Indirect Staff' if employee.classification == 'INDIRECT' else 'Direct Field Guard'
    age_label = _compute_age(employee.date_of_birth)
    gen_date = date.today().strftime('%d %b %Y')

    # CNIC status
    cnic_badge = ''
    if employee.cnic_expiry_date:
        days_left = (employee.cnic_expiry_date - date.today()).days
        if days_left < 0:
            cnic_badge = _badge_html('CNIC EXPIRED', 'EXPIRED')
        elif days_left <= 183:
            cnic_badge = _badge_html(f'CNIC EXPIRING ({days_left}D)', 'PENDING')
        else:
            cnic_badge = _badge_html('CNIC VALID', 'VERIFIED')

    # Query related records (tenant-scoped)
    documents = list(employee.documents.filter(is_deleted=False).select_related('verified_by').order_by('created_at'))
    trainings = list(employee.trainings.filter(is_deleted=False).order_by('-training_date', '-created_at'))
    references = list(employee.references.filter(is_deleted=False).order_by('name')) if include_references else []
    next_of_kin = list(employee.next_of_kin.filter(is_deleted=False).order_by('-is_primary', 'name')) if include_next_of_kin else []

    active_deps: List[Any] = []
    dep_history: List[Any] = []
    if is_security and include_deployments:
        try:
            from operations.models import Deployment
            all_deps = list(
                Deployment.objects.filter(company=company, employee=employee, is_deleted=False)
                .select_related('site', 'post', 'designation', 'crm_entity')
                .order_by('-start_date', '-created_at')
            )
            active_deps = [d for d in all_deps if d.status == 'ACTIVE']
            dep_history = all_deps[:6]
        except Exception:
            pass

    # Build ordered attachment annexes (documents + training certificates)
    attachments: List[Dict[str, Any]] = []
    annex_idx = 0
    for doc in documents:
        fpath = _safe_media_path(doc.file)
        if not fpath:
            continue
        ext = os.path.splitext(fpath)[1].lower()
        doc_title = doc.get_document_type_display() if hasattr(doc, 'get_document_type_display') else str(doc.document_type).replace('_', ' ')
        v_by = ''
        if doc.verified_by:
            v_by = (doc.verified_by.get_full_name() or doc.verified_by.username or '').strip()
        attachments.append({
            'key': f"doc-{doc.id}",
            'annex_label': _annex_label(annex_idx),
            'title': doc_title,
            'ref': doc.document_number or '',
            'status': doc.verification_status or 'UPLOADED',
            'date_label': _fmt_date(doc.issue_date) if doc.issue_date else (f"Exp: {_fmt_date(doc.expiry_date)}" if doc.expiry_date else ''),
            'verified_by': v_by,
            'notes': doc.notes or '',
            'file_path': fpath,
            'file_name': os.path.basename(fpath),
            'ext': ext,
            'is_image': ext in IMAGE_EXTS,
            'is_pdf': ext in PDF_EXTS,
            'page_count': _get_pdf_page_count(fpath) if ext in PDF_EXTS else (1 if ext in IMAGE_EXTS else None),
        })
        annex_idx += 1

    for tr in trainings:
        fpath = _safe_media_path(tr.certificate)
        if not fpath:
            continue
        ext = os.path.splitext(fpath)[1].lower()
        attachments.append({
            'key': f"tr-{tr.id}",
            'annex_label': _annex_label(annex_idx),
            'title': f"Training Certificate — {tr.training_type}",
            'ref': tr.institute_or_trainer or '',
            'status': tr.status or 'COMPLETED',
            'date_label': _fmt_date(tr.training_date),
            'verified_by': '',
            'notes': tr.notes or '',
            'file_path': fpath,
            'file_name': os.path.basename(fpath),
            'ext': ext,
            'is_image': ext in IMAGE_EXTS,
            'is_pdf': ext in PDF_EXTS,
            'page_count': _get_pdf_page_count(fpath) if ext in PDF_EXTS else (1 if ext in IMAGE_EXTS else None),
        })
        annex_idx += 1

    att_by_key = {a['key']: a for a in attachments}

    # Photo
    photo_uri = None
    if include_photo:
        photo_path = _safe_media_path(getattr(employee, 'photograph', None))
        if photo_path:
            photo_uri = _image_to_data_uri(photo_path)

    if include_photo:
        if photo_uri:
            photo_box = (
                f'<td width="102" valign="top" style="padding-right:10px;">'
                f'<table cellpadding="0" cellspacing="0" style="width:94px; height:112px; border:2px solid #0f2a4a; background-color:#e2e8f0;">'
                f'<tr><td align="center" valign="middle" style="padding:0;">'
                f'<img src="{photo_uri}" style="width:90px; height:108px;" />'
                f'</td></tr></table></td>'
            )
        else:
            photo_box = (
                '<td width="102" valign="top" style="padding-right:10px;">'
                '<table cellpadding="0" cellspacing="0" style="width:94px; height:112px; border:1.5px solid #94a3b8; background-color:#f1f5f9;">'
                '<tr><td align="center" valign="middle" style="font-size:8px; font-weight:bold; color:#64748b;">NO PHOTO</td></tr>'
                '</table></td>'
            )
    else:
        photo_box = ''

    # Hero badges
    badges = [_badge_html(employee.employment_status or 'ACTIVE', employee.employment_status or 'ACTIVE')]
    if cnic_badge:
        badges.append(cnic_badge)
    if any(d.document_type == 'POLICE_VERIFICATION' and d.verification_status == 'VERIFIED' for d in documents):
        badges.append(_badge_html('POLICE VERIFIED', 'VERIFIED'))
    if any(d.document_type == 'CRO' and d.verification_status == 'VERIFIED' for d in documents):
        badges.append(_badge_html('CRO CLEARED', 'VERIFIED'))
    if employee.is_guard_apsa_verified:
        badges.append(_badge_html('APSA VERIFIED', 'UPLOADED'))
    if employee.is_guard_vaccine:
        badges.append(_badge_html('VACCINATED', 'VERIFIED'))
    completed_tr_count = sum(1 for t in trainings if t.status == 'COMPLETED')
    if completed_tr_count > 0:
        badges.append(_badge_html(f"{completed_tr_count} TRAINING{'S' if completed_tr_count > 1 else ''}", 'UPLOADED'))

    current_dep = active_deps[0] if active_deps else None
    cur_dep_line = ''
    if current_dep:
        c_site = current_dep.site.name if current_dep.site else '—'
        c_client = f" ({current_dep.crm_entity.name})" if current_dep.crm_entity else ''
        c_post = f" — {current_dep.post.post_name}" if current_dep.post else ''
        c_dt = f" | Since {_fmt_date(current_dep.start_date)}" if current_dep.start_date else ''
        cur_dep_line = (
            f'<div style="margin-top:6px; padding-top:4px; border-top:0.5px dashed #94a3b8; font-size:8.5px; color:#334155;">'
            f'<strong>Current Assignment:</strong> {_esc(c_site)}{_esc(c_client)}{_esc(c_post)}{_esc(c_dt)}</div>'
        )

    # Section 1 profile pairs
    pairs: List[Tuple[str, str]] = [
        ('Full Name', full_name),
        ("Father's Name", employee.father_name or '—'),
        ('Guard / OSS Code' if is_security else 'Employee Code', official_code),
        ('Designation / Rank', desig_name),
        ('CNIC Number', employee.cnic_number or '—'),
        ('CNIC Validity', f"{_fmt_date(employee.cnic_issue_date)} to {_fmt_date(employee.cnic_expiry_date)}" if (employee.cnic_issue_date or employee.cnic_expiry_date) else '—'),
        ('Date of Birth', f"{_fmt_date(employee.date_of_birth)}{f' ({age_label})' if age_label else ''}" if employee.date_of_birth else '—'),
        ('Gender / Marital', f"{employee.gender or 'MALE'} / {employee.marital_status or 'SINGLE'}"),
        ('Contact Number', employee.phone or employee.telephone_number or '—'),
        ('Date of Joining', _fmt_date(employee.hire_date)),
        ('Station / City', city_label),
        ('Category', f"{bg_label} ({cls_label})" if is_security else cls_label),
    ]
    if employee.confirmation_date:
        pairs.append(('Confirmation Date', _fmt_date(employee.confirmation_date)))
    if employee.education:
        pairs.append(('Education', str(employee.education)))
    if employee.place_of_birth:
        pairs.append(('Place of Birth', str(employee.place_of_birth)))
    if not client_safe:
        pairs.extend([
            ('Internal System ID', employee.employee_code or '—'),
            ('Department', dept_name),
            ('Email', employee.email or '—'),
            ('Secondary Phone', employee.telephone_number or '—'),
        ])
        if employee.caste:
            pairs.append(('Caste', str(employee.caste)))
        if employee.ntn_number:
            pairs.append(('NTN #', str(employee.ntn_number)))
        if employee.eobi_number:
            pairs.append(('EOBI #', str(employee.eobi_number)))
        if employee.sessi_number:
            pairs.append(('SESSI #', str(employee.sessi_number)))
        if employee.insurance_policy_number:
            pairs.append(('Insurance Policy #', str(employee.insurance_policy_number)))

    profile_table_rows = ''
    for i in range(0, len(pairs), 2):
        l1, v1 = pairs[i]
        l2, v2 = pairs[i + 1] if i + 1 < len(pairs) else ('', '')
        profile_table_rows += (
            f'<tr>'
            f'<td width="19%" style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:8px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(l1)}</td>'
            f'<td width="31%" style="color:#0f172a; font-weight:bold; font-size:8.5px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(v1)}</td>'
            f'<td width="19%" style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:8px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(l2)}</td>'
            f'<td width="31%" style="color:#0f172a; font-weight:bold; font-size:8.5px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(v2)}</td>'
            f'</tr>'
        )
    if employee.current_address:
        profile_table_rows += (
            f'<tr>'
            f'<td style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:8px; padding:4px 6px; border:0.5px solid #cbd5e1;">Current Address</td>'
            f'<td colspan="3" style="color:#0f172a; font-weight:bold; font-size:8.5px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(employee.current_address)}</td>'
            f'</tr>'
        )
    if employee.permanent_address and employee.permanent_address != employee.current_address:
        profile_table_rows += (
            f'<tr>'
            f'<td style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:8px; padding:4px 6px; border:0.5px solid #cbd5e1;">Permanent Address</td>'
            f'<td colspan="3" style="color:#0f172a; font-weight:bold; font-size:8.5px; padding:4px 6px; border:0.5px solid #cbd5e1;">{_esc(employee.permanent_address)}</td>'
            f'</tr>'
        )

    sec_num = 1
    body_sections = f"""
    {_section_bar(f'{sec_num}. Personal & Identification Summary', 'Client Share Profile' if client_safe else 'Internal HR Dossier')}
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
        {profile_table_rows}
    </table>
    """

    # Section 2: Deployments
    if is_security and include_deployments and dep_history:
        sec_num += 1
        dep_rows = ''
        for d in dep_history:
            c_name = d.crm_entity.name if d.crm_entity else '—'
            s_name = d.site.name if d.site else '—'
            p_name = (d.post.post_name if d.post else '') or (d.designation.name if d.designation else '—')
            period = f"{_fmt_date(d.start_date)} to {_fmt_date(d.end_date) if d.end_date else 'Present'}"
            dep_rows += (
                f'<tr>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px; font-weight:bold;">{_esc(c_name)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(s_name)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(p_name)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:7.5px;">{_esc(period)}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1;">{_badge_html(d.status, d.status)}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Deployment & Duty Assignment Record', f'{len(active_deps)} Active')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="27%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">CLIENT</th>
                    <th width="25%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">SITE / LOCATION</th>
                    <th width="20%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">POST / POSITION</th>
                    <th width="17%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">PERIOD</th>
                    <th width="11%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">STATUS</th>
                </tr>
            </thead>
            <tbody>{dep_rows}</tbody>
        </table>
        """

    # Section 3: Verification Documents Checklist
    sec_num += 1
    if documents:
        doc_rows = ''
        for doc in documents:
            dt_label = doc.get_document_type_display() if hasattr(doc, 'get_document_type_display') else str(doc.document_type).replace('_', ' ')
            v_by = (doc.verified_by.get_full_name() or doc.verified_by.username or '—').strip() if doc.verified_by else '—'
            att = att_by_key.get(f"doc-{doc.id}")
            if att:
                kind = 'PDF' if att['is_pdf'] else ('Image' if att['is_image'] else 'File')
                pc = f", {att['page_count']}p" if att.get('page_count') else ''
                att_str = f"<strong style='color:#0f4c81;'>{_esc(att['annex_label'])}</strong> ({kind}{pc})"
            else:
                att_str = '<span style="color:#94a3b8;">Not attached</span>'
            doc_rows += (
                f'<tr>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px; font-weight:bold;">{_esc(dt_label)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(doc.document_number or "—")}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1;">{_badge_html(doc.verification_status, doc.verification_status)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(v_by)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{att_str}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Verification & Credentials Checklist', f'{len(documents)} Record(s)')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="30%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">DOCUMENT TYPE</th>
                    <th width="18%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">REF / NUMBER</th>
                    <th width="14%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">STATUS</th>
                    <th width="18%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">VERIFIED BY</th>
                    <th width="20%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">INCLUDED ANNEX</th>
                </tr>
            </thead>
            <tbody>{doc_rows}</tbody>
        </table>
        """
    else:
        body_sections += f"""
        {_section_bar(f'{sec_num}. Verification & Credentials Checklist', '0 Records')}
        <div style="border:0.5px dashed #cbd5e1; padding:6px 8px; font-size:8px; color:#64748b;">No verification documents uploaded yet.</div>
        """

    # Section 4: Training History
    if trainings:
        sec_num += 1
        tr_rows = ''
        for tr in trainings:
            att = att_by_key.get(f"tr-{tr.id}")
            att_str = f"<strong style='color:#0f4c81;'>{_esc(att['annex_label'])}</strong>" if att else '—'
            tr_rows += (
                f'<tr>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px; font-weight:bold;">{_esc(tr.training_type)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(_fmt_date(tr.training_date))}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(tr.institute_or_trainer or "—")}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1;">{_badge_html(tr.status, tr.status)}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{att_str}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Training & Certifications', f'{len(trainings)} Record(s)')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="36%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">COURSE / TRAINING</th>
                    <th width="16%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">DATE</th>
                    <th width="24%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">INSTITUTE / TRAINER</th>
                    <th width="12%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">STATUS</th>
                    <th width="12%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">CERT.</th>
                </tr>
            </thead>
            <tbody>{tr_rows}</tbody>
        </table>
        """

    # Optional References
    if include_references and references:
        sec_num += 1
        r_rows = ''
        for r in references:
            addr_rem = ' | '.join(x for x in [r.address, r.remarks] if x) or '—'
            r_rows += (
                f'<tr>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px; font-weight:bold;">{_esc(r.name)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(r.relationship or "—")}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(r.contact_number or "—")}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:7.5px;">{_esc(addr_rem)}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1;">{_badge_html("VERIFIED" if r.is_verified else "PENDING", "VERIFIED" if r.is_verified else "PENDING")}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Personal References & Vetting', f'{len(references)}')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="24%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">NAME</th>
                    <th width="16%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">RELATION</th>
                    <th width="16%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">CONTACT</th>
                    <th width="32%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">ADDRESS / REMARKS</th>
                    <th width="12%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">STATUS</th>
                </tr>
            </thead>
            <tbody>{r_rows}</tbody>
        </table>
        """

    # Optional Next of Kin
    if include_next_of_kin and next_of_kin:
        sec_num += 1
        k_rows = ''
        for k in next_of_kin:
            k_rows += (
                f'<tr>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px; font-weight:bold;">{_esc(k.name)}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(k.relationship or "—")}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(k.contact_number or "—")}</td>'
                f'<td style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_esc(k.cnic_number or "—")}</td>'
                f'<td align="center" style="padding:4px 6px; border:0.5px solid #cbd5e1; font-size:8px;">{_badge_html("PRIMARY", "VERIFIED") if k.is_primary else "Secondary"}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Next of Kin / Emergency Contact', f'{len(next_of_kin)}')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="28%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">NAME</th>
                    <th width="18%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">RELATION</th>
                    <th width="20%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">CONTACT</th>
                    <th width="22%" align="left" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">CNIC</th>
                    <th width="12%" align="center" style="padding:4px 6px; border:0.5px solid #94a3b8; font-size:7.5px; color:#334155;">PRIORITY</th>
                </tr>
            </thead>
            <tbody>{k_rows}</tbody>
        </table>
        """

    # Note any non-image non-PDF files (e.g. .docx)
    other_files = [a for a in attachments if not a['is_image'] and not a['is_pdf']]
    if include_documents and other_files:
        o_items = ''.join(
            f'<div style="font-size:8px; padding:2px 0;"><strong>{_esc(a["annex_label"])}:</strong> {_esc(a["title"])} — {_esc(a["file_name"])} (Word/External file)</div>'
            for a in other_files
        )
        body_sections += f"""
        {_section_bar('Other Attached Files (Non-PDF/Image)', f'{len(other_files)}')}
        <div style="border:0.5px solid #cbd5e1; background-color:#f8fafc; padding:6px 8px;">{o_items}</div>
        """

    profile_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <style>
            @page {{
                size: a4 portrait;
                margin: 10mm 11mm 12mm 11mm;
                @frame footer_frame {{
                    -pdf-frame-content: footer_content;
                    left: 11mm; right: 11mm; bottom: 4mm; height: 8mm;
                }}
            }}
            body {{
                font-family: Helvetica, Arial, sans-serif;
                color: #0f172a;
                font-size: 9px;
                line-height: 1.35;
            }}
        </style>
    </head>
    <body>
        <div id="footer_content" style="border-top:0.5px solid #cbd5e1; padding-top:3px; font-size:7px; color:#64748b;">
            <table width="100%" cellpadding="0" cellspacing="0">
                <tr>
                    <td>CONFIDENTIAL — Official Personnel Profile issued by {_esc(branding['company_name'])}. Valid solely for authorized client verification.</td>
                    <td align="right" style="color:#334155; font-weight:bold;">{_esc(full_name)} ({_esc(official_code)})</td>
                </tr>
            </table>
        </div>

        {_letterhead_html(branding, 'Security Personnel Profile' if is_security else 'Employee Profile', official_code, gen_date, compact=False)}

        <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f8fafc; border:1px solid #cbd5e1; padding:10px; margin-bottom:10px;">
            <tr>
                {photo_box}
                <td valign="top">
                    <table width="100%" cellpadding="0" cellspacing="0">
                        <tr>
                            <td valign="top">
                                <div style="font-size:15px; font-weight:bold; color:#0f2a4a;">{_esc(full_name)}</div>
                                {f'<div style="font-size:9px; color:#475569; margin-top:1px;">S/O {_esc(employee.father_name)}</div>' if employee.father_name else ''}
                                <div style="font-size:10px; font-weight:bold; color:#1e3a8a; margin-top:4px;">
                                    {_esc(desig_name)} {' | ' + _esc(bg_label) if is_security else ''}{' | ' + _esc(city_label) if city_label != '—' else ''}
                                </div>
                            </td>
                            <td width="110" align="right" valign="top">
                                <div style="font-size:7px; color:#64748b; font-weight:bold;">{'GUARD / OSS CODE' if is_security else 'EMPLOYEE CODE'}</div>
                                <div style="font-size:13px; font-weight:bold; color:#0f2a4a;">{_esc(official_code)}</div>
                            </td>
                        </tr>
                    </table>
                    <div style="margin-top:8px;">{' &nbsp; '.join(badges)}</div>
                    {cur_dep_line}
                </td>
            </tr>
        </table>

        {body_sections}

        <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:26px;">
            <tr>
                <td width="30%" align="center">
                    <div style="height:28px; border-bottom:1px solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:8px; font-weight:bold; color:#334155; padding-top:3px;">PREPARED BY (HR DEPT)</div>
                </td>
                <td width="5%">&nbsp;</td>
                <td width="30%" align="center">
                    <div style="height:28px; border-bottom:1px solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:8px; font-weight:bold; color:#334155; padding-top:3px;">VERIFIED BY (OPERATIONS)</div>
                </td>
                <td width="5%">&nbsp;</td>
                <td width="30%" align="center">
                    <div style="height:28px; border-bottom:1px solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:8px; font-weight:bold; color:#334155; padding-top:3px;">AUTHORIZED SIGNATORY</div>
                </td>
            </tr>
        </table>
    </body>
    </html>
    """

    # Render base Profile PDF
    base_pdf_bytes = _html_to_pdf_bytes(profile_html)

    if not include_documents or not attachments:
        safe_name = re.sub(r'[^A-Za-z0-9_-]+', '_', f"{official_code}_{full_name}").strip('_') or 'employee'
        return base_pdf_bytes, f"Profile_{safe_name}.pdf"

    # Merge base profile + every image annex page + ALL pages of EVERY uploaded PDF document
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        from PyPDF2 import PdfReader, PdfWriter

    writer = PdfWriter()
    try:
        base_reader = PdfReader(io.BytesIO(base_pdf_bytes))
        for page in base_reader.pages:
            writer.add_page(page)
    except Exception as exc:
        logger.exception("Failed reading generated base profile PDF: %s", exc)
        safe_name = re.sub(r'[^A-Za-z0-9_-]+', '_', f"{official_code}_{full_name}").strip('_') or 'employee'
        return base_pdf_bytes, f"Profile_{safe_name}.pdf"

    for att in attachments:
        if att['is_image']:
            img_uri = _image_to_data_uri(att['file_path'])
            if not img_uri:
                continue
            meta_bits = ' | '.join(x for x in [
                f"{full_name} ({official_code})",
                f"Ref: {att['ref']}" if att['ref'] else '',
                att['date_label'],
                f"Verified by: {att['verified_by']}" if att['verified_by'] else '',
            ] if x)
            annex_html = f"""
            <!DOCTYPE html>
            <html><head><meta charset="utf-8" />
            <style>@page {{ size: a4 portrait; margin: 10mm 11mm; }} body {{ font-family: Helvetica, Arial, sans-serif; color:#0f172a; }}</style>
            </head><body>
                {_letterhead_html(branding, f"{att['annex_label']} - {att['title']}", official_code, gen_date, compact=True)}
                <table width="100%" cellpadding="0" cellspacing="0" style="background-color:#f8fafc; border:0.5px solid #cbd5e1; margin-bottom:8px;">
                    <tr>
                        <td style="padding:5px 8px; font-size:8.5px;"><strong>{_esc(att['title'])}</strong> — {_esc(meta_bits)}</td>
                        <td width="90" align="right" style="padding:5px 8px;">{_badge_html(att['status'], att['status'])}</td>
                    </tr>
                </table>
                <div style="border:0.5px solid #cbd5e1; padding:6px; text-align:center;">
                    <img src="{img_uri}" style="max-width:184mm; max-height:230mm;" />
                </div>
                {f'<div style="margin-top:6px; font-size:8px; color:#475569;"><strong>Remarks:</strong> {_esc(att["notes"])}</div>' if att.get('notes') else ''}
            </body></html>
            """
            try:
                annex_bytes = _html_to_pdf_bytes(annex_html)
                a_reader = PdfReader(io.BytesIO(annex_bytes))
                for p in a_reader.pages:
                    writer.add_page(p)
            except Exception as exc:
                logger.warning("Failed rendering image annex %s: %s", att['file_name'], exc)

        elif att['is_pdf']:
            pc = att.get('page_count')
            pc_text = f"{pc} Page{'s' if pc != 1 else ''}" if pc else 'Attached PDF'
            meta_bits = ' | '.join(x for x in [
                f"{full_name} ({official_code})",
                f"Ref: {att['ref']}" if att['ref'] else '',
                att['date_label'],
                f"Verified by: {att['verified_by']}" if att['verified_by'] else '',
            ] if x)
            # Clean cover sheet introducing the full multi-page PDF document right after it
            cover_html = f"""
            <!DOCTYPE html>
            <html><head><meta charset="utf-8" />
            <style>@page {{ size: a4 portrait; margin: 12mm; }} body {{ font-family: Helvetica, Arial, sans-serif; color:#0f172a; }}</style>
            </head><body>
                {_letterhead_html(branding, f"{att['annex_label']} - Attached Document", official_code, gen_date, compact=True)}
                <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:70mm; border:2px solid #0f2a4a; background-color:#f8fafc;">
                    <tr>
                        <td align="center" style="padding:26px 20px;">
                            <div style="font-size:11px; font-weight:bold; color:#1e3a8a; letter-spacing:1px;">{_esc(att['annex_label'])}</div>
                            <div style="font-size:20px; font-weight:bold; color:#0f2a4a; margin-top:8px;">{_esc(att['title'])}</div>
                            <div style="font-size:10px; color:#475569; margin-top:10px;">{_esc(meta_bits)}</div>
                            <div style="margin-top:14px;">{_badge_html(att['status'], att['status'])} &nbsp; {_badge_html(pc_text, 'UPLOADED')}</div>
                            <div style="font-size:8.5px; color:#64748b; margin-top:16px;">File: {_esc(att['file_name'])}<br/>Full document pages follow immediately after this cover sheet.</div>
                        </td>
                    </tr>
                </table>
            </body></html>
            """
            try:
                cover_bytes = _html_to_pdf_bytes(cover_html)
                c_reader = PdfReader(io.BytesIO(cover_bytes))
                for p in c_reader.pages:
                    writer.add_page(p)
            except Exception as exc:
                logger.warning("Failed rendering PDF annex cover for %s: %s", att['file_name'], exc)

            # Append EVERY single page of the uploaded PDF document
            try:
                doc_reader = PdfReader(att['file_path'])
                if getattr(doc_reader, 'is_encrypted', False):
                    try:
                        doc_reader.decrypt('')
                    except Exception:
                        pass
                for p in doc_reader.pages:
                    writer.add_page(p)
            except Exception as exc:
                logger.warning("Failed merging uploaded PDF %s: %s", att['file_path'], exc)
                err_html = f"""
                <!DOCTYPE html><html><head><meta charset="utf-8" /></head>
                <body style="font-family:Helvetica,Arial,sans-serif; padding:40px;">
                    <div style="border:1px solid #fecaca; background-color:#fef2f2; color:#991b1b; padding:18px;">
                        <strong>{_esc(att['annex_label'])}: {_esc(att['title'])}</strong><br/>
                        Could not embed pages from {_esc(att['file_name'])} (file may be password-protected or corrupted).
                    </div>
                </body></html>
                """
                try:
                    e_reader = PdfReader(io.BytesIO(_html_to_pdf_bytes(err_html)))
                    for p in e_reader.pages:
                        writer.add_page(p)
                except Exception:
                    pass

    merged_out = io.BytesIO()
    writer.write(merged_out)
    safe_name = re.sub(r'[^A-Za-z0-9_-]+', '_', f"{official_code}_{full_name}").strip('_') or 'employee'
    return merged_out.getvalue(), f"Profile_{safe_name}.pdf"
