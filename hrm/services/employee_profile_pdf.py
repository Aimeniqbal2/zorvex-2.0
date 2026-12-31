"""
hrm/services/employee_profile_pdf.py

Generates a complete, multi-page, client-ready A4 Employee / Security Guard Profile PDF
matching the EmployeeProfilePrintModal preview design:
  - Page 1+: Executive Profile Dossier (tenant letterhead, aspect-fitted portrait photo,
    soft hero identity card with pastel status tags, clean 2-column summary grid,
    deployment record, verification checklist, training history, optional references &
    next of kin, bottom sign-off block & footer).
  - Annex Pages (Images): Compact letterhead + Annex bar + full uploaded image scan
    on a single A4 page (no wasted blank cover sheet).
  - Annex Pages (PDFs): Every page of every uploaded PDF document is scaled cleanly
    and placed directly beneath the compact letterhead + Annex bar on the SAME A4 page
    (no wasted empty cover sheet page!).

Uses xhtml2pdf + pypdf (with PyPDF2 fallback).
"""
import base64
import html as html_lib
import io
import logging
import os
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings

logger = logging.getLogger(__name__)

# Standard A4 Portrait dimensions in PDF points (1 mm = 72 / 25.4 pt)
MM_TO_PT = 72.0 / 25.4
A4_W = 210.0 * MM_TO_PT   # ~595.28 pt
A4_H = 297.0 * MM_TO_PT   # ~841.89 pt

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

IMAGE_EXTS = {
    '.jpg', '.jpeg', '.jfif', '.jpe', '.jif', '.pjpeg', '.pjp',
    '.png', '.webp', '.gif', '.bmp', '.dib',
    '.tif', '.tiff', '.ico', '.avif', '.heic', '.heif',
}
PDF_EXTS = {'.pdf'}

MIME_BY_EXT = {
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.jfif': 'image/jpeg',
    '.jpe': 'image/jpeg',
    '.jif': 'image/jpeg',
    '.pjpeg': 'image/jpeg',
    '.pjp': 'image/jpeg',
    '.png': 'image/png',
    '.webp': 'image/webp',
    '.gif': 'image/gif',
    '.bmp': 'image/bmp',
    '.dib': 'image/bmp',
    '.tif': 'image/tiff',
    '.tiff': 'image/tiff',
    '.ico': 'image/x-icon',
    '.avif': 'image/avif',
    '.heic': 'image/heic',
    '.heif': 'image/heif',
    '.svg': 'image/svg+xml',
    '.pdf': 'application/pdf',
}

_HEIF_REGISTERED = False


def _ensure_heif_support() -> None:
    """Optionally register pillow-heif opener for HEIC/HEIF scans when installed."""
    global _HEIF_REGISTERED
    if _HEIF_REGISTERED:
        return
    _HEIF_REGISTERED = True
    try:
        import pillow_heif  # type: ignore
        pillow_heif.register_heif_opener()
    except Exception:
        pass


def _sniff_mime_from_header(file_path: str) -> Optional[str]:
    """Detect image/PDF format from magic bytes when extension is missing or misleading."""
    try:
        with open(file_path, 'rb') as fh:
            head = fh.read(32)
    except Exception:
        return None
    if head.startswith(b'%PDF-'):
        return 'application/pdf'
    if head.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if head.startswith((b'GIF87a', b'GIF89a')):
        return 'image/gif'
    if len(head) >= 12 and head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'image/webp'
    if head.startswith(b'BM'):
        return 'image/bmp'
    if head.startswith((b'II*\x00', b'MM\x00*')):
        return 'image/tiff'
    if head.startswith(b'\x00\x00\x01\x00'):
        return 'image/x-icon'
    if len(head) >= 12 and head[4:8] == b'ftyp':
        brand = head[8:12].lower()
        if brand in (b'avif', b'avis'):
            return 'image/avif'
        if brand in (b'heic', b'heix', b'hevc', b'hevx', b'mif1', b'msf1'):
            return 'image/heic'
    return None


def _detect_file_kind(file_path: str) -> str:
    """Classify an attachment strictly as 'pdf', 'image', or 'other' using ext + magic bytes."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext in PDF_EXTS:
        return 'pdf'
    if ext in IMAGE_EXTS:
        return 'image'
    sniffed = _sniff_mime_from_header(file_path)
    if sniffed == 'application/pdf':
        return 'pdf'
    if sniffed and sniffed.startswith('image/'):
        return 'image'
    # Last-resort Pillow probe for unusual/missing extensions
    try:
        _ensure_heif_support()
        from PIL import Image
        with Image.open(file_path) as im:
            if im.format:
                return 'image'
    except Exception:
        pass
    return 'other'


def _can_decode_image(file_path: str) -> bool:
    """Check whether Pillow (plus optional pillow-heif) can decode this image for PDF embedding."""
    _ensure_heif_support()
    try:
        from PIL import Image
        with Image.open(file_path) as im:
            im.load()
        return True
    except Exception:
        sniffed = _sniff_mime_from_header(file_path)
        ext = os.path.splitext(file_path)[1].lower()
        # Allow standard JPEG/PNG bytes through fallback data URI even if Pillow raised a minor warning
        if ext in {'.jpg', '.jpeg', '.jfif', '.jpe', '.jif', '.pjpeg', '.pjp', '.png'} or sniffed in ('image/jpeg', 'image/png'):
            return True
        return False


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
    raw_name = str(file_field.name).strip()
    if not raw_name or raw_name.lower() in ('none', 'null', 'undefined', '1'):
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
        cleaned = raw_name.lstrip('/\\')
        if cleaned.startswith('media/') or cleaned.startswith('media\\'):
            cleaned = cleaned[6:]
        candidate = os.path.realpath(os.path.join(media_root, cleaned))
        if candidate.startswith(media_root + os.sep) and os.path.isfile(candidate):
            return candidate
    except Exception:
        pass
    return None


def _normalize_image_mode(im, bg_color=(255, 255, 255)):
    """Convert any PIL image mode (CMYK, RGBA, LA, P, 1, I;16, F, etc.) cleanly to RGB."""
    from PIL import Image
    if im.mode == 'RGB':
        return im
    if im.mode == 'RGBA':
        bg = Image.new('RGB', im.size, bg_color)
        bg.paste(im, mask=im.split()[3])
        return bg
    if im.mode == 'LA':
        rgba = im.convert('RGBA')
        bg = Image.new('RGB', rgba.size, bg_color)
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    if im.mode == 'P':
        if 'transparency' in im.info:
            rgba = im.convert('RGBA')
            bg = Image.new('RGB', rgba.size, bg_color)
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        return im.convert('RGB')
    if im.mode in ('I;16', 'I;16L', 'I;16B', 'I;16N'):
        return im.point(lambda p: p * (1.0 / 256.0)).convert('L').convert('RGB')
    return im.convert('RGB')


def _image_to_data_uri(
    file_path: Optional[str],
    *,
    cover_size: Optional[Tuple[int, int]] = None,
    max_size: Tuple[int, int] = (1600, 2200),
    preserve_alpha: bool = False,
) -> Optional[str]:
    """
    Convert a local image file (JPG, JPEG, JFIF, PNG, WEBP, GIF, BMP, TIFF, AVIF, ICO, HEIC*)
    to a baseline RGB JPEG (or PNG when preserve_alpha=True) data URI safe for xhtml2pdf.
    - cover_size: center-upper-crops cleanly like CSS `object-fit: cover` (prevents squished photos).
    - max_size: preserves exact aspect ratio like CSS `object-fit: contain`.
    """
    if not file_path or not os.path.isfile(file_path):
        return None
    ext = os.path.splitext(file_path)[1].lower()
    _ensure_heif_support()
    try:
        from PIL import Image, ImageOps
        with Image.open(file_path) as im:
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass

            if cover_size:
                if im.mode not in ('RGB', 'L'):
                    im = _normalize_image_mode(im, bg_color=(241, 245, 249))
                elif im.mode == 'L':
                    im = im.convert('RGB')
                im = ImageOps.fit(im, cover_size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.22))
                buf = io.BytesIO()
                im.save(buf, format='JPEG', quality=92, optimize=True, progressive=False)
                b64 = base64.b64encode(buf.getvalue()).decode('ascii')
                return f"data:image/jpeg;base64,{b64}"

            if preserve_alpha and im.mode in ('RGBA', 'LA', 'P'):
                im = im.convert('RGBA')
                im.thumbnail(max_size, Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, format='PNG', optimize=True)
                b64 = base64.b64encode(buf.getvalue()).decode('ascii')
                return f"data:image/png;base64,{b64}"

            im = _normalize_image_mode(im, bg_color=(255, 255, 255))
            im.thumbnail(max_size, Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format='JPEG', quality=88, optimize=True, progressive=False)
            b64 = base64.b64encode(buf.getvalue()).decode('ascii')
            return f"data:image/jpeg;base64,{b64}"
    except Exception as exc:
        logger.debug("Pillow normalization skipped for %s: %s", file_path, exc)

    try:
        mime = MIME_BY_EXT.get(ext) or _sniff_mime_from_header(file_path) or 'image/jpeg'
        if not mime.startswith('image/'):
            mime = 'image/jpeg'
        with open(file_path, 'rb') as fh:
            b64 = base64.b64encode(fh.read()).decode('ascii')
        return f"data:{mime};base64,{b64}"
    except Exception:
        return None


def _get_image_display_dims(file_path: Optional[str], max_w: float, max_h: float) -> Tuple[float, float]:
    """Computes proportional display width/height (in any consistent unit, e.g. mm or pt) so xhtml2pdf never stretches logos or scans."""
    if not file_path or not os.path.isfile(file_path):
        return max_w, max_h
    _ensure_heif_support()
    try:
        from PIL import Image, ImageOps
        with Image.open(file_path) as im:
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass
            w, h = im.size
            if w <= 0 or h <= 0:
                return max_w, max_h
            scale = min(max_w / float(w), max_h / float(h))
            return round(w * scale, 1), round(h * scale, 1)
    except Exception:
        return max_w, max_h


def _resolve_branding(company) -> Dict[str, Any]:
    branding = {
        'company_name': company.name if company else 'Security Services',
        'logo_path': None,
        'logo_data_uri': None,
        'logo_w': 48,
        'logo_h': 48,
        'logo_sm_w': 32,
        'logo_sm_h': 32,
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
        branding['logo_data_uri'] = _image_to_data_uri(
            logo_path,
            max_size=(480, 240),
            preserve_alpha=True,
        )
        branding['logo_w'], branding['logo_h'] = _get_image_display_dims(logo_path, 28.0, 14.5)
        branding['logo_sm_w'], branding['logo_sm_h'] = _get_image_display_dims(logo_path, 22.0, 10.5)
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
        if getattr(reader, 'is_encrypted', False):
            try:
                reader.decrypt('')
            except Exception:
                pass
        return len(reader.pages)
    except Exception:
        return None


def _badge_html(label: str, status_key: str = 'ACTIVE') -> str:
    bg, color, border = _status_colors(status_key)
    return (
        f'<span style="background-color:{bg}; color:{color}; border:0.6pt solid {border}; '
        f'padding:1.4pt 5.5pt; font-size:6.3pt; font-weight:bold;">{_esc(str(label).upper())}</span>'
    )


def _letterhead_html(
    branding: Dict[str, Any],
    title: str,
    official_code: str,
    gen_date: str,
    compact: bool = False,
) -> str:
    if branding.get('logo_data_uri'):
        lw = branding['logo_sm_w'] if compact else branding['logo_w']
        lh = branding['logo_sm_h'] if compact else branding['logo_h']
        logo_cell = f'<img src="{branding["logo_data_uri"]}" style="width:{lw}mm; height:{lh}mm;" />'
        logo_td_w = f"{max(lw + 3.0, 13.0 if compact else 18.0):.1f}mm"
    else:
        initials = ''.join(w[0].upper() for w in (branding['company_name'] or 'SC').split()[:2] if w) or 'SS'
        sz = 10.5 if compact else 14.0
        fs = 10 if compact else 14
        logo_cell = (
            f'<table cellpadding="0" cellspacing="0" style="width:{sz}mm; height:{sz}mm; background-color:#0f2a4a;">'
            f'<tr><td align="center" valign="middle" style="font-size:{fs}pt; font-weight:bold; color:#ffffff;">{_esc(initials)}</td></tr>'
            f'</table>'
        )
        logo_td_w = f"{sz + 2.5:.1f}mm"

    border_pt = '1.2pt' if compact else '1.8pt'
    pad_bottom = '3pt' if compact else '5.5pt'
    margin_bottom = '3pt' if compact else '7pt'
    name_fs = '10.8pt' if compact else '13.5pt'
    badge_fs = '6.6pt' if compact else '7.2pt'
    badge_pad = '2pt 6.5pt' if compact else '2.8pt 8.5pt'
    right_td_w = '66mm' if compact else '58mm'

    # Keep all lines inside ONE <p> using <br/> — xhtml2pdf adds huge default vertical margins between <div>s inside table cells
    info_html = f'<span style="font-size:{name_fs}; font-weight:bold; color:#0f2a4a;">{_esc(branding["company_name"])}</span>'
    if not compact:
        contact_parts = [p for p in [
            f"Tel: {branding['phone']}" if branding.get('phone') else '',
            branding.get('email') or '',
            branding.get('website') or '',
        ] if p]
        if branding.get('address'):
            info_html += f'<br/><span style="font-size:7pt; color:#475569;">{_esc(branding["address"])}</span>'
        if contact_parts:
            info_html += f'<br/><span style="font-size:7pt; color:#475569;">{_esc("  •  ".join(contact_parts))}</span>'

    badge_line = (
        f'<span style="background-color:#0f2a4a; color:#ffffff; padding:{badge_pad}; '
        f'font-size:{badge_fs}; font-weight:bold;">{_esc(title.upper())}</span>'
    )
    meta_line = (
        f'<span style="font-size:6.8pt; color:#475569;">'
        f'Code: <strong style="color:#0f172a;">{_esc(official_code)}</strong> &nbsp;|&nbsp; '
        f'Date: <strong style="color:#0f172a;">{_esc(gen_date)}</strong></span>'
    )

    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="border:none; margin:0; padding:0;">
        <tr>
            <td width="{logo_td_w}" valign="middle" style="border:none; padding:0 0 {pad_bottom} 0;">{logo_cell}</td>
            <td valign="middle" style="border:none; padding:0 6pt {pad_bottom} 4pt;">
                <p style="margin:0; padding:0; line-height:1.28;">{info_html}</p>
            </td>
            <td width="{right_td_w}" align="right" valign="middle" style="border:none; padding:0 0 {pad_bottom} 0;">
                <p style="margin:0; padding:0; text-align:right; line-height:1.65;">{badge_line}<br/>{meta_line}</p>
            </td>
        </tr>
    </table>
    <table width="100%" cellpadding="0" cellspacing="0" style="border:none; margin:0 0 {margin_bottom} 0; padding:0;">
        <tr><td style="border:none; border-top:{border_pt} solid #0f2a4a; height:0.5pt; font-size:0.5pt; line-height:0.5pt;">&nbsp;</td></tr>
    </table>
    """


def _section_bar(title: str, right_note: str = '') -> str:
    # NOTE: Put border-left strictly on the FIRST <td>, NEVER on <table> — xhtml2pdf inherits table border-left onto every cell!
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="margin-top:7pt; margin-bottom:3pt; border:none;">
        <tr>
            <td width="72%" valign="middle" style="background-color:#f1f5f9; border-left:3pt solid #0f2a4a; border-top:0.5pt solid #e2e8f0; border-bottom:0.8pt solid #cbd5e1; border-right:none; padding:3.5pt 7pt; font-size:7.6pt; font-weight:bold; color:#0f2a4a;">{_esc(title.upper())}</td>
            <td width="28%" align="right" valign="middle" style="background-color:#f1f5f9; border-top:0.5pt solid #e2e8f0; border-bottom:0.8pt solid #cbd5e1; border-right:0.5pt solid #e2e8f0; border-left:none; padding:3.5pt 7pt; font-size:6.6pt; font-weight:bold; color:#64748b;">{_esc(right_note)}</td>
        </tr>
    </table>
    """


def _annex_header_bar(title: str, meta_bits: str, status_key: str, page_info: str = '') -> str:
    right_bits = _badge_html(status_key, status_key)
    if page_info:
        right_bits = f'<span style="font-size:6.6pt; color:#475569; font-weight:bold; padding-right:5pt;">{_esc(page_info)}</span> {right_bits}'
    # Border applied on outer cells only so no stray vertical divider cuts between title and badge
    return f"""
    <table width="100%" cellpadding="0" cellspacing="0" style="border:none; margin-bottom:4pt;">
        <tr>
            <td valign="middle" style="background-color:#f8fafc; border-left:0.6pt solid #cbd5e1; border-top:0.6pt solid #cbd5e1; border-bottom:0.6pt solid #cbd5e1; border-right:none; padding:3.5pt 7pt; font-size:7.4pt; color:#0f172a;">
                <strong style="color:#0f2a4a;">{_esc(title)}</strong>
                {f'<span style="color:#475569;"> — {_esc(meta_bits)}</span>' if meta_bits else ''}
            </td>
            <td width="46mm" align="right" valign="middle" style="background-color:#f8fafc; border-top:0.6pt solid #cbd5e1; border-bottom:0.6pt solid #cbd5e1; border-right:0.6pt solid #cbd5e1; border-left:none; padding:3.5pt 7pt;">{right_bits}</td>
        </tr>
    </table>
    """


def _render_annex_overlay_pdf(
    branding: Dict[str, Any],
    header_badge_title: str,
    official_code: str,
    gen_date: str,
    att_title: str,
    meta_bits: str,
    status_key: str,
    page_info_label: str,
    footer_left: str,
    footer_right: str,
) -> bytes:
    """
    Creates a transparent A4 overlay PDF holding ONLY the compact top Annex heading bar
    and bottom footer line, so an uploaded PDF document page merges directly beneath
    the heading on the SAME single A4 page (no blank cover page!).
    """
    overlay_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <style>
            @page {{
                size: a4 portrait;
                @frame header_frame {{
                    -pdf-frame-content: annex_hdr;
                    left: 10mm;
                    right: 10mm;
                    top: 6mm;
                    height: 23mm;
                }}
                @frame footer_frame {{
                    -pdf-frame-content: annex_ftr;
                    left: 10mm;
                    right: 10mm;
                    bottom: 3mm;
                    height: 6mm;
                }}
            }}
            body {{
                font-family: Helvetica, Arial, sans-serif;
                color: #0f172a;
                margin: 0;
                padding: 0;
            }}
        </style>
    </head>
    <body>
        <div id="annex_hdr">
            {_letterhead_html(branding, header_badge_title, official_code, gen_date, compact=True)}
            {_annex_header_bar(att_title, meta_bits, status_key, page_info=page_info_label)}
        </div>
        <div id="annex_ftr" style="border-top:0.5pt solid #cbd5e1; padding-top:2.5pt; font-size:6.8pt; color:#64748b;">
            <table width="100%" cellpadding="0" cellspacing="0">
                <tr>
                    <td>{_esc(footer_left)}</td>
                    <td align="right" style="color:#334155; font-weight:bold;">{_esc(footer_right)}</td>
                </tr>
            </table>
        </div>
        <p style="font-size:1pt;">&nbsp;</p>
    </body>
    </html>
    """
    return _html_to_pdf_bytes(overlay_html)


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
    Build a complete multi-page A4 PDF matching EmployeeProfilePrintModal's clean layout.
    Every attached PDF page and image scan sits directly beneath its compact Annex heading
    on the SAME A4 page — zero wasted blank cover sheets.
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

    # CNIC status badge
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

    # Build ordered attachment annexes
    attachments: List[Dict[str, Any]] = []
    annex_idx = 0
    for doc in documents:
        fpath = _safe_media_path(doc.file)
        if not fpath:
            continue
        ext = os.path.splitext(fpath)[1].lower()
        kind = _detect_file_kind(fpath)
        is_pdf = kind == 'pdf'
        is_image = kind == 'image' and _can_decode_image(fpath)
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
            'is_image': is_image,
            'is_pdf': is_pdf,
            'page_count': _get_pdf_page_count(fpath) if is_pdf else (1 if is_image else None),
        })
        annex_idx += 1

    for tr in trainings:
        fpath = _safe_media_path(tr.certificate)
        if not fpath:
            continue
        ext = os.path.splitext(fpath)[1].lower()
        kind = _detect_file_kind(fpath)
        is_pdf = kind == 'pdf'
        is_image = kind == 'image' and _can_decode_image(fpath)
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
            'is_image': is_image,
            'is_pdf': is_pdf,
            'page_count': _get_pdf_page_count(fpath) if is_pdf else (1 if is_image else None),
        })
        annex_idx += 1

    att_by_key = {a['key']: a for a in attachments}

    # Estimate total annex pages so Page 1..N numbering matches cleanly
    embeddable_attachments = [a for a in attachments if a['is_image'] or a['is_pdf']] if include_documents else []
    total_annex_pages = sum((a.get('page_count') or 1) for a in embeddable_attachments)
    total_pages_est = 1 + total_annex_pages

    # Portrait photo — properly cropped (cover fit) so it NEVER stretches/squishes
    photo_uri = None
    if include_photo:
        photo_path = _safe_media_path(getattr(employee, 'photograph', None))
        if photo_path:
            photo_uri = _image_to_data_uri(photo_path, cover_size=(340, 415))

    if include_photo:
        if photo_uri:
            photo_box = (
                f'<td width="30mm" valign="top" style="border:none; padding-right:3.5mm;">'
                f'<table cellpadding="0" cellspacing="0" style="border:1.5pt solid #0f2a4a; background-color:#e2e8f0;">'
                f'<tr><td align="center" valign="middle" style="border:none; padding:0;">'
                f'<img src="{photo_uri}" style="width:26mm; height:31.5mm;" />'
                f'</td></tr></table></td>'
            )
        else:
            photo_box = (
                '<td width="30mm" valign="top" style="border:none; padding-right:3.5mm;">'
                '<table cellpadding="0" cellspacing="0" style="width:26mm; height:31.5mm; border:1pt solid #94a3b8; background-color:#f1f5f9;">'
                '<tr><td align="center" valign="middle" style="border:none; font-size:7pt; font-weight:bold; color:#64748b;">NO PHOTO</td></tr>'
                '</table></td>'
            )
    else:
        photo_box = ''

    # Hero compliance badges (matching EmployeeProfilePrintModal order & labels)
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
    cur_dep_text = ''
    if current_dep:
        c_site = current_dep.site.name if current_dep.site else '—'
        c_client = f" ({current_dep.crm_entity.name})" if current_dep.crm_entity else ''
        c_post = f" — {current_dep.post.post_name}" if current_dep.post else ''
        c_dt = f" • Since {_fmt_date(current_dep.start_date)}" if current_dep.start_date else ''
        cur_dep_text = f"{c_site}{c_client}{c_post}{c_dt}"

    # Section 1 profile pairs
    pairs: List[Tuple[str, str]] = [
        ('Full Name', full_name),
        ("Father's Name", employee.father_name or '—'),
        ('Guard / OSS Code' if is_security else 'Employee Code', official_code),
        ('Designation / Rank', desig_name),
        ('CNIC Number', employee.cnic_number or '—'),
        ('CNIC Validity', f"{_fmt_date(employee.cnic_issue_date)} to {_fmt_date(employee.cnic_expiry_date)}" if (employee.cnic_issue_date or employee.cnic_expiry_date) else '—'),
        ('Date of Birth', f"{_fmt_date(employee.date_of_birth)}{f' ({age_label})' if age_label else ''}" if employee.date_of_birth else '—'),
        ('Gender / Marital Status', f"{employee.gender or 'MALE'} • {employee.marital_status or 'SINGLE'}"),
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
            ('Email Address', employee.email or '—'),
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
            f'<td width="20%" style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:7pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(l1)}</td>'
            f'<td width="30%" style="color:#0f172a; font-weight:bold; font-size:7.3pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(v1)}</td>'
            f'<td width="20%" style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:7pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(l2)}</td>'
            f'<td width="30%" style="color:#0f172a; font-weight:bold; font-size:7.3pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(v2)}</td>'
            f'</tr>'
        )
    if employee.current_address:
        profile_table_rows += (
            f'<tr>'
            f'<td style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:7pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">Current Address</td>'
            f'<td colspan="3" style="color:#0f172a; font-weight:bold; font-size:7.3pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(employee.current_address)}</td>'
            f'</tr>'
        )
    if employee.permanent_address and employee.permanent_address != employee.current_address:
        profile_table_rows += (
            f'<tr>'
            f'<td style="background-color:#f8fafc; color:#475569; font-weight:bold; font-size:7pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">Permanent Address</td>'
            f'<td colspan="3" style="color:#0f172a; font-weight:bold; font-size:7.3pt; padding:3pt 6pt; border:0.5pt solid #e2e8f0;">{_esc(employee.permanent_address)}</td>'
            f'</tr>'
        )

    sec_num = 1
    body_sections = f"""
    {_section_bar(f'{sec_num}. Personal & Identification Summary', 'Client Share Profile' if client_safe else 'Internal HR Dossier')}
    <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.8pt solid #cbd5e1;">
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
            period = f"{_fmt_date(d.start_date)} → {_fmt_date(d.end_date) if d.end_date else 'Present'}"
            dep_rows += (
                f'<tr>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; font-weight:bold; color:#0f172a;">{_esc(c_name)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; color:#0f172a;">{_esc(s_name)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; color:#0f172a;">{_esc(p_name)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:6.8pt; color:#334155;">{_esc(period)}</td>'
                f'<td align="center" style="padding:3pt 4pt; border:0.5pt solid #e2e8f0;">{_badge_html(d.status, d.status)}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Deployment & Duty Assignment Record', f'{len(active_deps)} Active')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.7pt solid #cbd5e1;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="25%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">CLIENT</th>
                    <th width="24%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">SITE / LOCATION</th>
                    <th width="21%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">POST / POSITION</th>
                    <th width="19%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">PERIOD</th>
                    <th width="11%" align="center" style="padding:3.5pt 4pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">STATUS</th>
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
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; font-weight:bold; color:#0f172a;">{_esc(dt_label)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; color:#0f172a;">{_esc(doc.document_number or "—")}</td>'
                f'<td align="center" style="padding:3pt 4pt; border:0.5pt solid #e2e8f0;">{_badge_html(doc.verification_status, doc.verification_status)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt; color:#0f172a;">{_esc(v_by)}</td>'
                f'<td style="padding:3pt 6pt; border:0.5pt solid #e2e8f0; font-size:7.2pt;">{att_str}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Verification & Credentials Checklist', f'{len(documents)} Record(s)')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.7pt solid #cbd5e1;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="30%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">DOCUMENT TYPE</th>
                    <th width="18%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">REF / NUMBER</th>
                    <th width="14%" align="center" style="padding:3.5pt 4pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">STATUS</th>
                    <th width="18%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">VERIFIED BY</th>
                    <th width="20%" align="left" style="padding:3.5pt 6pt; border:0.5pt solid #cbd5e1; font-size:6.8pt; color:#334155;">ATTACHMENT</th>
                </tr>
            </thead>
            <tbody>{doc_rows}</tbody>
        </table>
        """
    else:
        body_sections += f"""
        {_section_bar(f'{sec_num}. Verification & Credentials Checklist', '0 Records')}
        <div style="border:0.6pt dashed #cbd5e1; padding:7pt 9pt; font-size:7.8pt; color:#64748b;">No verification documents uploaded yet.</div>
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
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt; font-weight:bold;">{_esc(tr.training_type)}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(_fmt_date(tr.training_date))}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(tr.institute_or_trainer or "—")}</td>'
                f'<td align="center" style="padding:4.5pt 5pt; border:0.5pt solid #e2e8f0;">{_badge_html(tr.status, tr.status)}</td>'
                f'<td align="center" style="padding:4.5pt 5pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{att_str}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Training & Certifications', f'{len(trainings)} Record(s)')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.8pt solid #cbd5e1;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="36%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">COURSE / TRAINING</th>
                    <th width="16%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">DATE</th>
                    <th width="24%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">INSTITUTE / TRAINER</th>
                    <th width="12%" align="center" style="padding:5pt 5pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">STATUS</th>
                    <th width="12%" align="center" style="padding:5pt 5pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">CERT.</th>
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
            addr_rem = ' • '.join(x for x in [r.address, r.remarks] if x) or '—'
            r_rows += (
                f'<tr>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt; font-weight:bold;">{_esc(r.name)}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(r.relationship or "—")}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(r.contact_number or "—")}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.4pt;">{_esc(addr_rem)}</td>'
                f'<td align="center" style="padding:4.5pt 5pt; border:0.5pt solid #e2e8f0;">{_badge_html("VERIFIED" if r.is_verified else "PENDING", "VERIFIED" if r.is_verified else "PENDING")}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Personal References & Vetting', f'{len(references)}')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.8pt solid #cbd5e1;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="24%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">NAME</th>
                    <th width="16%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">RELATION</th>
                    <th width="16%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">CONTACT</th>
                    <th width="32%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">ADDRESS / REMARKS</th>
                    <th width="12%" align="center" style="padding:5pt 5pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">STATUS</th>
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
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt; font-weight:bold;">{_esc(k.name)}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(k.relationship or "—")}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(k.contact_number or "—")}</td>'
                f'<td style="padding:4.5pt 7pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_esc(k.cnic_number or "—")}</td>'
                f'<td align="center" style="padding:4.5pt 5pt; border:0.5pt solid #e2e8f0; font-size:7.8pt;">{_badge_html("PRIMARY", "VERIFIED") if k.is_primary else "Secondary"}</td>'
                f'</tr>'
            )
        body_sections += f"""
        {_section_bar(f'{sec_num}. Next of Kin / Emergency Contact', f'{len(next_of_kin)}')}
        <table width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse; border:0.8pt solid #cbd5e1;">
            <thead>
                <tr style="background-color:#f8fafc;">
                    <th width="28%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">NAME</th>
                    <th width="18%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">RELATION</th>
                    <th width="20%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">CONTACT</th>
                    <th width="22%" align="left" style="padding:5pt 7pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">CNIC</th>
                    <th width="12%" align="center" style="padding:5pt 5pt; border:0.6pt solid #cbd5e1; font-size:7.3pt; color:#334155;">PRIORITY</th>
                </tr>
            </thead>
            <tbody>{k_rows}</tbody>
        </table>
        """

    # Note non-image/non-PDF files (e.g. .docx)
    other_files = [a for a in attachments if not a['is_image'] and not a['is_pdf']]
    if include_documents and other_files:
        o_items = ''.join(
            f'<div style="font-size:7.8pt; padding:2pt 0;"><strong>{_esc(a["annex_label"])}:</strong> {_esc(a["title"])} — {_esc(a["file_name"])} (External file)</div>'
            for a in other_files
        )
        body_sections += f"""
        {_section_bar('Other Attached Files (Non-PDF/Image)', f'{len(other_files)}')}
        <div style="border:0.6pt solid #cbd5e1; background-color:#f8fafc; padding:6pt 8pt;">{o_items}</div>
        """

    # Push signature block neatly near bottom when profile fits easily on 1 page
    has_many_sections = (
        len(dep_history) > 5
        or len(documents) > 6
        or len(trainings) > 4
        or len(references) > 4
        or len(next_of_kin) > 4
    )
    sig_html = """
        <table width="100%" cellpadding="0" cellspacing="0" style="border:none; margin-top:4pt;">
            <tr>
                <td width="30%" align="center" style="border:none;">
                    <div style="height:20pt; border-bottom:0.9pt solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:6.8pt; font-weight:bold; color:#334155; padding-top:2.5pt;">PREPARED BY (HR DEPT)</div>
                </td>
                <td width="5%" style="border:none;">&nbsp;</td>
                <td width="30%" align="center" style="border:none;">
                    <div style="height:20pt; border-bottom:0.9pt solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:6.8pt; font-weight:bold; color:#334155; padding-top:2.5pt;">VERIFIED BY (OPERATIONS)</div>
                </td>
                <td width="5%" style="border:none;">&nbsp;</td>
                <td width="30%" align="center" style="border:none;">
                    <div style="height:20pt; border-bottom:0.9pt solid #0f2a4a;">&nbsp;</div>
                    <div style="font-size:6.8pt; font-weight:bold; color:#334155; padding-top:2.5pt;">AUTHORIZED SIGNATORY</div>
                </td>
            </tr>
        </table>
    """
    footer_bar_html = f"""
        <div style="border-top:0.5pt solid #cbd5e1; padding-top:3pt; margin-top:4pt; font-size:6.4pt; color:#64748b;">
            <table width="100%" cellpadding="0" cellspacing="0" style="border:none;">
                <tr>
                    <td style="border:none;">CONFIDENTIAL — Official Personnel Profile issued by {_esc(branding['company_name'])}. Valid solely for authorized client verification.</td>
                    <td width="28mm" align="right" style="border:none; color:#334155; font-weight:bold;">Page 1{f' of {total_pages_est}' if total_pages_est > 1 else ''}</td>
                </tr>
            </table>
        </div>
    """

    if has_many_sections:
        page1_extra_css = "margin: 8mm 10mm 11mm 10mm;"
        page1_footer_frame = """
                @frame footer_frame {
                    -pdf-frame-content: footer_content;
                    left: 10mm; right: 10mm; bottom: 3.5mm; height: 7mm;
                }"""
        page1_body_sig = f'<div style="margin-top:16pt;">{sig_html}</div>'
        page1_footer_div = f'<div id="footer_content">{footer_bar_html}</div>'
    else:
        # Anchor signature + confidential line cleanly at the exact bottom of Page 1 just like the preview modal
        page1_extra_css = "margin: 8mm 10mm 23mm 10mm;"
        page1_footer_frame = """
                @frame footer_frame {
                    -pdf-frame-content: footer_content;
                    left: 10mm; right: 10mm; bottom: 4mm; height: 17.5mm;
                }"""
        page1_body_sig = ''
        page1_footer_div = f'<div id="footer_content">{sig_html}{footer_bar_html}</div>'

    # Build flattened Hero Identity Card HTML (single <p>+<br/> so xhtml2pdf adds ZERO extra div margins)
    hero_info = f'<span style="font-size:13.5pt; font-weight:bold; color:#0f2a4a;">{_esc(full_name)}</span>'
    if employee.father_name:
        hero_info += f'<br/><span style="font-size:7.6pt; color:#475569;">S/O {_esc(employee.father_name)}</span>'
    meta_sub = _esc(desig_name)
    if is_security:
        meta_sub += f' <span style="color:#64748b; font-weight:normal;">&nbsp;•&nbsp; {_esc(bg_label)}</span>'
    if city_label != '—':
        meta_sub += f' <span style="color:#64748b; font-weight:normal;">&nbsp;•&nbsp; {_esc(city_label)}</span>'
    hero_info += f'<br/><span style="font-size:8.4pt; font-weight:bold; color:#1e3a8a;">{meta_sub}</span>'
    hero_info += f'<br/><span style="font-size:3pt;">&nbsp;</span><br/>{" &nbsp; ".join(badges)}'

    id_label = 'GUARD ID / CODE' if is_security else 'EMPLOYEE ID'
    hero_row_span = ' rowspan="2"' if cur_dep_text else ''
    hero_bottom_border = '' if cur_dep_text else ' border-bottom:0.8pt solid #cbd5e1;'

    if include_photo:
        if photo_uri:
            hero_photo_td = (
                f'<td{hero_row_span} width="29mm" valign="middle" '
                f'style="background-color:#f3f7fc; border-left:0.8pt solid #cbd5e1; border-top:0.8pt solid #cbd5e1; border-bottom:0.8pt solid #cbd5e1; border-right:none; padding:6pt 0 6pt 7pt;">'
                f'<img src="{photo_uri}" style="width:25.5mm; height:31mm; border:1.4pt solid #0f2a4a;" />'
                f'</td>'
            )
        else:
            hero_photo_td = (
                f'<td{hero_row_span} width="29mm" valign="middle" '
                f'style="background-color:#f3f7fc; border-left:0.8pt solid #cbd5e1; border-top:0.8pt solid #cbd5e1; border-bottom:0.8pt solid #cbd5e1; border-right:none; padding:6pt 0 6pt 7pt;">'
                f'<table cellpadding="0" cellspacing="0" style="width:25.5mm; height:31mm; border:1pt solid #94a3b8; background-color:#f1f5f9;">'
                f'<tr><td align="center" valign="middle" style="border:none; font-size:7pt; font-weight:bold; color:#64748b;">NO PHOTO</td></tr>'
                f'</table></td>'
            )
        hero_info_left_border = 'border-left:none;'
    else:
        hero_photo_td = ''
        hero_info_left_border = 'border-left:0.8pt solid #cbd5e1;'

    hero_assign_row = ''
    if cur_dep_text:
        hero_assign_row = (
            f'<tr><td colspan="2" valign="middle" '
            f'style="background-color:#f3f7fc; {hero_info_left_border} border-right:0.8pt solid #cbd5e1; border-bottom:0.8pt solid #cbd5e1; border-top:0.5pt dashed #cbd5e1; padding:3.5pt 8pt 5pt 5pt; font-size:7pt; color:#334155;">'
            f'<p style="margin:0; padding:0; line-height:1.25;"><strong>Current Assignment:</strong> {_esc(cur_dep_text)}</p>'
            f'</td></tr>'
        )

    hero_card_html = f"""
        <table width="100%" cellpadding="0" cellspacing="0" style="border:none; margin-bottom:7pt;">
            <tr>
                {hero_photo_td}
                <td valign="middle" style="background-color:#f3f7fc; {hero_info_left_border} border-top:0.8pt solid #cbd5e1; border-right:none;{hero_bottom_border} padding:6pt 4pt 4pt 5pt;">
                    <p style="margin:0; padding:0; line-height:1.42;">{hero_info}</p>
                </td>
                <td width="32mm" align="right" valign="top" style="background-color:#f3f7fc; border-left:none; border-top:0.8pt solid #cbd5e1; border-right:0.8pt solid #cbd5e1;{hero_bottom_border} padding:7pt 8pt 4pt 4pt;">
                    <p style="margin:0; padding:0; text-align:right; line-height:1.3;">
                        <span style="font-size:6pt; color:#64748b; font-weight:bold;">{id_label}</span><br/>
                        <span style="font-size:11.5pt; font-weight:bold; color:#0f2a4a;">{_esc(official_code)}</span>
                    </p>
                </td>
            </tr>
            {hero_assign_row}
        </table>
    """

    profile_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <style>
            @page {{
                size: a4 portrait;
                {page1_extra_css}
                {page1_footer_frame}
            }}
            body {{
                font-family: Helvetica, Arial, sans-serif;
                color: #0f172a;
                font-size: 7.5pt;
                line-height: 1.3;
            }}
        </style>
    </head>
    <body>
        {page1_footer_div}

        {_letterhead_html(branding, 'Security Personnel Profile' if is_security else 'Employee Profile', official_code, gen_date, compact=False)}

        <!-- Hero Identity Card matching EmployeeProfilePrintModal -->
        {hero_card_html}

        {body_sections}

        {page1_body_sig}
    </body>
    </html>
    """

    base_pdf_bytes = _html_to_pdf_bytes(profile_html)
    safe_name = re.sub(r'[^A-Za-z0-9_-]+', '_', f"{official_code}_{full_name}").strip('_') or 'employee'

    if not embeddable_attachments:
        return base_pdf_bytes, f"Profile_{safe_name}.pdf"

    # Merge base profile + image annexes + PDF annexes (heading + document on SAME A4 page!)
    try:
        from pypdf import PageObject, PdfReader, PdfWriter, Transformation
    except ImportError:
        from PyPDF2 import PageObject, PdfReader, PdfWriter, Transformation  # type: ignore

    writer = PdfWriter()
    try:
        base_reader = PdfReader(io.BytesIO(base_pdf_bytes))
        base_page_count = len(base_reader.pages)
        for page in base_reader.pages:
            writer.add_page(page)
    except Exception as exc:
        logger.exception("Failed reading generated base profile PDF: %s", exc)
        return base_pdf_bytes, f"Profile_{safe_name}.pdf"

    # Compute exact total pages now that we know actual base_page_count
    total_final_pages = base_page_count + total_annex_pages
    running_page_num = base_page_count
    footer_left = f"{branding['company_name']} — {full_name} ({official_code})"

    for att in embeddable_attachments:
        meta_bits = ' • '.join(x for x in [
            f"{full_name} ({official_code})",
            f"Ref: {att['ref']}" if att['ref'] else '',
            att['date_label'],
            f"Verified by: {att['verified_by']}" if att['verified_by'] else '',
        ] if x)

        if att['is_image']:
            running_page_num += 1
            img_uri = _image_to_data_uri(att['file_path'], max_size=(1650, 2300))
            if not img_uri:
                running_page_num -= 1
                continue
            img_w, img_h = _get_image_display_dims(att['file_path'], 182.0, 232.0)
            annex_html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8" />
                <style>
                    @page {{
                        size: a4 portrait;
                        margin: 6mm 10mm 11mm 10mm;
                        @frame footer_frame {{
                            -pdf-frame-content: img_ftr;
                            left: 10mm; right: 10mm; bottom: 3mm; height: 6mm;
                        }}
                    }}
                    body {{ font-family: Helvetica, Arial, sans-serif; color:#0f172a; margin:0; padding:0; }}
                </style>
            </head>
            <body>
                <div id="img_ftr" style="border-top:0.5pt solid #cbd5e1; padding-top:2.5pt; font-size:6.8pt; color:#64748b;">
                    <table width="100%" cellpadding="0" cellspacing="0">
                        <tr>
                            <td>{_esc(footer_left)}</td>
                            <td align="right" style="color:#334155; font-weight:bold;">Page {running_page_num} of {total_final_pages}</td>
                        </tr>
                    </table>
                </div>
                {_letterhead_html(branding, f"{att['annex_label']} • {att['title']}", official_code, gen_date, compact=True)}
                {_annex_header_bar(att['title'], meta_bits, att['status'])}
                <table width="100%" cellpadding="0" cellspacing="0" style="border:0.7pt solid #cbd5e1; background-color:#ffffff;">
                    <tr>
                        <td align="center" valign="middle" style="border:none; height:234mm; padding:3mm;">
                            <img src="{img_uri}" style="width:{img_w}mm; height:{img_h}mm;" />
                        </td>
                    </tr>
                </table>
                {f'<div style="margin-top:5pt; font-size:7.4pt; color:#475569;"><strong>Remarks:</strong> {_esc(att["notes"])}</div>' if att.get('notes') else ''}
            </body>
            </html>
            """
            try:
                annex_bytes = _html_to_pdf_bytes(annex_html)
                a_reader = PdfReader(io.BytesIO(annex_bytes))
                for p in a_reader.pages:
                    writer.add_page(p)
            except Exception as exc:
                logger.warning("Failed rendering image annex %s: %s", att['file_name'], exc)

        elif att['is_pdf']:
            try:
                doc_reader = PdfReader(att['file_path'])
                if getattr(doc_reader, 'is_encrypted', False):
                    try:
                        doc_reader.decrypt('')
                    except Exception:
                        pass
                doc_pages = list(doc_reader.pages)
                doc_total = len(doc_pages)

                # Available placement box strictly below compact header strip and above footer line
                left_m = 10.0 * MM_TO_PT
                right_m = 10.0 * MM_TO_PT
                top_hdr_h = 31.0 * MM_TO_PT
                bot_ftr_h = 10.0 * MM_TO_PT
                box_x = left_m
                box_y = bot_ftr_h
                box_w = A4_W - left_m - right_m
                box_h = A4_H - top_hdr_h - bot_ftr_h
                pad = 3.0

                for p_idx, src_page in enumerate(doc_pages, start=1):
                    running_page_num += 1
                    p_info = f"Doc Page {p_idx}/{doc_total}" if doc_total > 1 else "1 Page"
                    hdr_title = f"{att['annex_label']} • {att['title']}"
                    overlay_bytes = _render_annex_overlay_pdf(
                        branding=branding,
                        header_badge_title=hdr_title,
                        official_code=official_code,
                        gen_date=gen_date,
                        att_title=att['title'],
                        meta_bits=meta_bits,
                        status_key=att['status'],
                        page_info_label=p_info,
                        footer_left=footer_left,
                        footer_right=f"Page {running_page_num} of {total_final_pages}",
                    )

                    try:
                        if hasattr(src_page, 'transfer_rotation_to_content'):
                            try:
                                src_page.transfer_rotation_to_content()
                            except Exception:
                                pass

                        mb = src_page.mediabox
                        x0 = float(mb.left)
                        y0 = float(mb.bottom)
                        src_w = float(mb.width)
                        src_h = float(mb.height)

                        if src_w > 0 and src_h > 0:
                            inner_w = max(10.0, box_w - 2.0 * pad)
                            inner_h = max(10.0, box_h - 2.0 * pad)
                            scale = min(inner_w / src_w, inner_h / src_h)
                            draw_w = src_w * scale
                            draw_h = src_h * scale
                            tx = box_x + pad + (inner_w - draw_w) / 2.0
                            ty = box_y + pad + (inner_h - draw_h) / 2.0

                            canvas_page = PageObject.create_blank_page(width=A4_W, height=A4_H)
                            overlay_reader = PdfReader(io.BytesIO(overlay_bytes))
                            if len(overlay_reader.pages) > 0:
                                canvas_page.merge_page(overlay_reader.pages[0])

                            tf = Transformation().translate(-x0, -y0).scale(scale, scale).translate(tx, ty)
                            canvas_page.merge_transformed_page(src_page, tf)
                            writer.add_page(canvas_page)
                        else:
                            writer.add_page(src_page)
                    except Exception as page_exc:
                        logger.warning(
                            "Could not overlay Annex heading on %s page %s (%s); appending raw page.",
                            att['file_name'], p_idx, page_exc,
                        )
                        writer.add_page(src_page)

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
    return merged_out.getvalue(), f"Profile_{safe_name}.pdf"
