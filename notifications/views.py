import logging
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from erp_core.views import TenantModelViewSet
from .models import Notification
from .serializers import NotificationSerializer
from .services import sync_operational_alerts, user_has_module_access, MODULE_CODE_MAP

logger = logging.getLogger(__name__)


class NotificationViewSet(TenantModelViewSet):
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user

        # Physical barrier: Users strictly view their own inbox
        qs = qs.filter(user=user)

        # Defense-in-depth: Strict Module Access Barrier
        # Filter out any notifications for modules the user is not authorized to access
        if not getattr(user, 'is_superuser', False) and getattr(user, 'role', '') not in ('super_admin', 'admin'):
            allowed_modules = [
                m for m in ['OPERATIONS', 'HR', 'FINANCE', 'INVENTORY', 'CRM', 'SYSTEM']
                if user_has_module_access(user, m)
            ]
            qs = qs.filter(module__in=allowed_modules)

        # Optional query filters
        module_param = self.request.query_params.get('module')
        if module_param:
            qs = qs.filter(module__iexact=module_param.strip())

        unread_param = self.request.query_params.get('unread')
        if unread_param in ('true', '1', 'True'):
            qs = qs.filter(is_read=False)

        severity_param = self.request.query_params.get('severity')
        if severity_param:
            qs = qs.filter(severity__iexact=severity_param.strip())

        return qs.order_by('-created_at')

    def list(self, request, *args, **kwargs):
        # Auto-sync smart operational alerts if user has 0 notifications or if explicitly requested
        company = getattr(request.user, 'company', None)
        auto_sync = request.query_params.get('sync') in ('true', '1')
        
        # If user has no notifications yet, trigger initial smart alert generation
        if company and (auto_sync or not Notification.objects.filter(user=request.user, company=company, is_deleted=False).exists()):
            try:
                sync_operational_alerts(company, user=request.user)
            except Exception as e:
                logger.error("Auto-sync of operational alerts failed: %s", e)

        return super().list(request, *args, **kwargs)

    def perform_create(self, serializer):
        user = serializer.validated_data.get('user') or self.request.user
        company = getattr(self.request.user, 'company', None) or getattr(user, 'company', None)
        serializer.save(user=user, company=company)

    @action(detail=False, methods=['post'], url_path='mark-all-read')
    def mark_all_read(self, request):
        qs = self.get_queryset().filter(is_read=False)
        module = request.data.get('module') or request.query_params.get('module')
        if module and module.upper() != 'ALL':
            qs = qs.filter(module=module.upper())

        updated_count = qs.update(is_read=True)
        return Response({
            'success': True,
            'updated_count': updated_count,
            'message': 'Notifications marked as read.'
        }, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='mark-read')
    def mark_read(self, request, pk=None):
        notif = self.get_object()
        notif.is_read = True
        notif.save(update_fields=['is_read'])
        return Response({
            'success': True,
            'notification': self.get_serializer(notif).data
        })

    @action(detail=False, methods=['post'], url_path='sync-alerts')
    def sync_alerts(self, request):
        company = getattr(request.user, 'company', None)
        if not company:
            return Response({'error': 'No active company found.'}, status=status.HTTP_400_BAD_REQUEST)

        sync_operational_alerts(company, user=request.user)
        return Response({
            'success': True,
            'message': 'Operational alerts synchronized successfully.'
        }, status=status.HTTP_200_OK)

    @action(detail=False, methods=['get'], url_path='unread-summary')
    def unread_summary(self, request):
        """
        Lightweight endpoint for live header polling.
        Returns total unread count and count per module in one grouped query.
        """
        from django.db.models import Count
        qs = self.get_queryset().filter(is_read=False)
        grouped = qs.values('module').annotate(cnt=Count('id'))
        module_counts = {row['module']: row['cnt'] for row in grouped}
        total_unread = sum(module_counts.values())

        return Response({
            'total_unread': total_unread,
            'module_counts': module_counts
        }, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='clear-all')
    def clear_all(self, request):
        """Soft-deletes all read notifications for current user."""
        qs = self.get_queryset().filter(is_read=True)
        deleted_count = qs.update(is_deleted=True)
        return Response({
            'success': True,
            'deleted_count': deleted_count,
            'message': 'Read notifications cleared.'
        }, status=status.HTTP_200_OK)
