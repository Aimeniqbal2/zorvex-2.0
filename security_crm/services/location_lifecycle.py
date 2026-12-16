import logging
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)


def sync_scheduled_location_inactivations(company=None, force=False):
    """
    Automatically activates scheduled inactivations whose inactive_effective_date <= today.
    Locations with a future inactive_effective_date (> today) remain active until that date arrives.
    Safe and idempotent; throttled via per-company 60s cache unless force=True.
    """
    company_key = getattr(company, 'id', company) or 'all'
    cache_key = f"loc_lifecycle_sync_{company_key}"
    if not force:
        try:
            if cache.get(cache_key):
                return
        except Exception:
            pass

    from security_crm.models import ClientLocation
    from operations.models import OperationalSite

    today = timezone.now().date()
    base_filters = {
        'is_deleted': False,
        'is_active': True,
        'inactive_effective_date__isnull': False,
        'inactive_effective_date__lte': today,
    }
    if company is not None:
        base_filters['company'] = company

    due_locs = list(ClientLocation.objects.filter(**base_filters).select_related('customer'))
    if due_locs:
        due_ids = [loc.id for loc in due_locs]
        ClientLocation.objects.filter(id__in=due_ids).update(is_active=False)
        for loc in due_locs:
            try:
                OperationalSite.objects.filter(
                    company=loc.company,
                    crm_entity=loc.customer,
                    name__iexact=loc.name,
                    is_deleted=False,
                ).update(
                    is_active=False,
                    inactive_effective_date=loc.inactive_effective_date,
                )
            except Exception as exc:
                logger.warning("Failed syncing inactivation for OperationalSite %s: %s", loc.name, exc)

    due_sites_qs = OperationalSite.objects.filter(**base_filters)
    if due_sites_qs.exists():
        due_sites_qs.update(is_active=False)

    # Also apply any due location effective revisions (service requirements, rates, allowances, taxes)
    try:
        from security_crm.services.location_revisions import sync_due_location_revisions
        sync_due_location_revisions(company=company)
    except Exception as exc:
        logger.warning("Failed syncing due location revisions: %s", exc)

    try:
        cache.set(cache_key, 1, 60)
    except Exception:
        pass


def is_site_visible_for_month(is_active: bool, inactive_effective_date, year: int, month: int) -> bool:
    """
    Returns True if a location/site is active OR was inactivated in (or after) the target (year, month).
    Legacy inactive sites with no effective date remain hidden.
    """
    if is_active:
        return True
    if inactive_effective_date is not None:
        return (inactive_effective_date.year, inactive_effective_date.month) >= (year, month)
    return False
