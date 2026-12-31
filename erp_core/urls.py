from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.views.static import serve
from accounts.views import CustomTokenObtainPairView, SecurityTokenRefreshView
from erp_core.search_views import GlobalSearchView
from django.views.generic import RedirectView
import erp_core.audit_signals
from erp_core.admin_audit import enhance_all_registered_admins

# Enhance all registered ModelAdmins across all ERP apps with universal audit capabilities
enhance_all_registered_admins()

urlpatterns = [
    # Redirect Django root to the React application (Vite 5173 in dev, /app/ in production)
    path('', RedirectView.as_view(url='http://localhost:5173/app/' if getattr(settings, 'DEBUG', True) else '/app/', permanent=False), name='root_redirect'),

    path('admin/', admin.site.urls),
    
    # JWT Auth Endpoints
    path('api/auth/login/', CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/auth/refresh/', SecurityTokenRefreshView.as_view(), name='token_refresh'),
    
    # ERP Module Endpoints
    path('api/companies/', include('companies.urls')),
    path('api/accounts/', include('accounts.urls')),
    path('api/subscriptions/', include('subscriptions.urls')),
    path('api/inventory/', include('inventory.urls')),
    path('api/services/', include('services.urls')),
    path('api/sales/', include('sales.urls')),
    path('api/hrm/', include('hrm.urls')),
    path('api/finance/', include('finance.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/reports/', include('reports.urls')),
    path('api/crm/', include('crm.urls')),
    path('api/purchasing/', include('purchasing.urls')),
    path('api/operations/', include('operations.urls')),
    path('api/billing/', include('billing.urls')),
    path('api/communications/', include('communications.urls')),
    path('api/platform/', include('platform_core.urls', namespace='platform_core')),
    path('api/security/crm/', include('security_crm.urls', namespace='security_crm')),
    path('api/industries/mobile/hrm/', include('industries.mobile.hrm.urls')),

    # Global cross-module search
    path('api/search/', GlobalSearchView.as_view(), name='global_search'),
]

from django.http import HttpResponseForbidden
from django.views.decorators.clickjacking import xframe_options_sameorigin
import mimetypes
import os

# Register common image/document MIME types missing from minimal Linux /etc/mime.types
# (e.g. python:3.12-slim often lacks .jfif/.jif/.pjpeg/.webp/.avif/.heic/.heif, causing
# Django static serve to return application/octet-stream so browsers hide or download scans).
_EXTRA_MIME_TYPES = {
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
    '.avif': 'image/avif',
    '.heic': 'image/heic',
    '.heif': 'image/heif',
    '.ico': 'image/x-icon',
    '.svg': 'image/svg+xml',
    '.svgz': 'image/svg+xml',
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.csv': 'text/csv',
    '.txt': 'text/plain',
}
for _ext, _mime in _EXTRA_MIME_TYPES.items():
    mimetypes.add_type(_mime, _ext)


def _hrm_media_serve_with_mime(request, path, document_root=None, show_indexes=False):
    response = serve(request, path, document_root=document_root, show_indexes=show_indexes)
    ext = os.path.splitext(path or '')[1].lower()
    expected_mime = _EXTRA_MIME_TYPES.get(ext)
    if expected_mime:
        current_ct = (response.get('Content-Type') or '').split(';')[0].strip().lower()
        if not current_ct or current_ct in ('application/octet-stream', 'binary/octet-stream'):
            response['Content-Type'] = expected_mime
    return response


def block_sensitive_media(request, path):
    return HttpResponseForbidden("Direct access to sensitive attachments is forbidden. Please use the authenticated API endpoint.")

hrm_media_serve = xframe_options_sameorigin(_hrm_media_serve_with_mime)

urlpatterns += [
    # Employee profile photos for roster, identity badge & modal display (routed via both /media/ and /api/hrm/ for reverse proxy compatibility)
    re_path(r'^media/hrm/employee_photos/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'employee_photos')}),
    re_path(r'^api/hrm/employee_photos/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'employee_photos')}),
    # Employee verification documents & scans
    re_path(r'^media/hrm/employee_documents/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'employee_documents')}),
    re_path(r'^api/hrm/employee_documents/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'employee_documents')}),
    # Employee training certificates & credentials
    re_path(r'^media/hrm/training_certificates/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'training_certificates')}),
    re_path(r'^api/hrm/training_certificates/(?P<path>.*)$', hrm_media_serve, {'document_root': os.path.join(str(settings.MEDIA_ROOT), 'hrm', 'training_certificates')}),
    re_path(r'^media/crm/(?P<path>.*)$', block_sensitive_media),
    re_path(r'^media/operations/incidents/(?P<path>.*)$', block_sensitive_media),
    re_path(r'^media/finance/(?P<path>.*)$', block_sensitive_media),
    re_path(r'^media/purchasing/(?P<path>.*)$', block_sensitive_media),
    re_path(r'^media/hrm/(?P<path>.*)$', block_sensitive_media),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]
