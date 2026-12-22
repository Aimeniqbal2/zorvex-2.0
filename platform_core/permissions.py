"""
platform_core/permissions.py

Module-aware DRF permission class.

Usage on a ViewSet:
    from platform_core.permissions import ModulePermission

    class InventoryViewSet(TenantModelViewSet):
        required_module = 'inventory'
        permission_classes = [IsAuthenticated, RolePermission, ModulePermission]

The class reads `required_module` from the view instance.
If the attribute is absent, the check is a no-op (backward-compatible).

Returns HTTP 403 with structured JSON when the module is disabled.
"""
import logging
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import PermissionDenied

from .services import is_module_enabled

logger = logging.getLogger(__name__)


class ModulePermission(BasePermission):
    """
    DRF permission that enforces module-level feature gating.

    The view must declare:
        required_module = '<module_code>'   # e.g. 'inventory', 'hr', 'pos'

    If the attribute is missing or None, the permission is granted
    (safe default for platform endpoints that have no module mapping).

    Isolation guarantee: company is always resolved from the authenticated
    user's company_id — never from a query parameter — so Company A cannot
    use Company B's module state.
    """

    message = "This module is not enabled for your company."

    def has_permission(self, request, view):
        # Superusers bypass module gating entirely
        if request.user and request.user.is_superuser:
            return True

        # Read the module code declared on the view class
        module_code = getattr(view, 'required_module', None)
        if not module_code:
            return True   # No module declared — no restriction

        if not (request.user and request.user.is_authenticated):
            return False

        company_id = getattr(request.user, 'company_id', None)
        if not company_id:
            # Users without a company (e.g. platform-level staff) pass through;
            # their access is governed purely by RBAC.
            return True

        from rest_framework.permissions import SAFE_METHODS

        enabled = is_module_enabled(company_id, module_code)
        if not enabled:
            if module_code == 'hr' and request.method in SAFE_METHODS:
                enabled = is_module_enabled(company_id, 'operations') or is_module_enabled(company_id, 'security_ops')
            elif module_code in ('security_ops', 'operations'):
                enabled = is_module_enabled(company_id, 'operations') or is_module_enabled(company_id, 'security_ops')

        if not enabled:
            logger.info(
                "Module '%s' is disabled for company %s — blocking user %s",
                module_code, company_id, request.user.pk,
            )
            # Raise a structured 403 so the response body includes module name
            raise PermissionDenied(
                detail={
                    'detail': self.message,
                    'module': module_code,
                }
            )

        # Check if the user is in CUSTOM mode and whether they have access
        if getattr(request.user, 'access_mode', 'FULL_COMPANY') == 'CUSTOM':
            codes = [module_code]
            if module_code == 'billing':
                codes.extend(['finance', 'security_finance', 'security_ops', 'operations'])
            elif module_code == 'payroll':
                codes.extend(['hr', 'finance', 'security_finance', 'security_ops', 'operations'])
            elif module_code in ('finance', 'security_finance'):
                codes.extend(['finance', 'security_finance', 'billing', 'security_ops', 'operations'])
            elif module_code in ('purchasing', 'vendors', 'vendor_management'):
                codes.extend(['purchasing', 'vendors', 'vendor_management', 'finance', 'security_finance', 'inventory', 'security_ops', 'operations'])
            elif module_code in ('inventory', 'security_inventory', 'store'):
                codes.extend(['inventory', 'security_inventory', 'store', 'security_ops', 'operations', 'purchasing', 'vendors'])
            elif module_code in ('security_ops', 'operations'):
                codes.extend(['security_ops', 'operations', 'guards_staff'])
                if request.method in SAFE_METHODS:
                    codes.extend(['inventory', 'security_inventory', 'store', 'store_equipment', 'purchasing', 'vendors', 'vendors_purchasing'])
            elif module_code == 'hr' and request.method in SAFE_METHODS:
                # Read-only lookups (e.g. designations, workforce lists for rosters/deployments/store/purchasing)
                codes.extend(['operations', 'security_ops', 'guards_staff', 'inventory', 'security_inventory', 'store', 'store_equipment', 'purchasing', 'vendors', 'vendors_purchasing'])

            has_user_access = request.user.custom_module_access.filter(
                module__code__in=codes,
                enabled=True
            ).exists()
            if not has_user_access:
                logger.info(
                    "User '%s' is restricted from module '%s'",
                    request.user.pk, module_code,
                )
                raise PermissionDenied(
                    detail={
                        'detail': "You do not have permission to access this module.",
                        'module': module_code,
                    }
                )

        return True
