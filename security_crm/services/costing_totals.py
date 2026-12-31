"""
security_crm/services/costing_totals.py

Single authoritative source of truth for the Fast Costing Grid Monthly Sale formula:
    monthly_sale = total_sale + (strength * service_charges) + (strength * food_allowance)

Consumed by:
- security_crm (CostingGridView, ProposalVersion)
- reports (CEO Executive Command Cockpit)
- finance (Executive Finance Dashboard)
"""
from decimal import Decimal
from typing import Dict, Any


def get_company_costing_monthly_sale_totals(company) -> Dict[str, Any]:
    """
    Aggregates live active client-location costing metrics across the company using
    the exact same deduplication rules as CostingGridView (active customer, non-deleted
    proposal/version/service lines, active non-deleted locations).

    Returns Decimal-safe floats for KPI display without modifying any invoice or GL table.
    """
    if not company:
        return {
            'monthly_sale': 0.0,
            'base_sale': 0.0,
            'service_charges': 0.0,
            'food_allowance': 0.0,
            'strength': 0,
            'locations_count': 0,
        }

    from security_crm.models import ProposalVersion

    versions = (
        ProposalVersion.objects.filter(
            company=company,
            is_deleted=False,
            proposal__is_deleted=False,
            proposal__customer__isnull=False,
            proposal__customer__is_deleted=False,
            proposal__customer__active=True,
        )
        .select_related('proposal', 'proposal__customer')
        .prefetch_related('service_lines', 'service_lines__location')
        .order_by('-proposal__created_at', '-version_number')[:1000]
    )

    seen_customer_locations = set()
    total_base = Decimal('0.00')
    total_sc = Decimal('0.00')
    total_fa = Decimal('0.00')
    total_strength = 0
    locations_count = 0

    for ver in versions:
        cust = ver.proposal.customer
        lines = [
            l for l in ver.service_lines.all()
            if not l.is_deleted and (not l.location or (not l.location.is_deleted and l.location.is_active))
        ]
        if not lines:
            continue

        loc_map = {}
        for line in lines:
            loc_id = str(line.location_id) if line.location else 'default'
            loc_name = line.location.name if line.location else cust.name
            if loc_id not in loc_map:
                loc_map[loc_id] = {
                    'location_id': loc_id if loc_id != 'default' else None,
                    'location_name': loc_name,
                    'lines': [],
                }
            loc_map[loc_id]['lines'].append(line)

        sc_per_guard = Decimal(str(ver.service_charges_per_guard if ver.service_charges_per_guard is not None else 3000))

        for loc_info in loc_map.values():
            loc_clean_name = (loc_info['location_name'] or '').strip().lower()
            loc_key_name = (str(cust.id), loc_clean_name)
            loc_key_id = (str(cust.id), str(loc_info['location_id'])) if loc_info['location_id'] else None

            if loc_key_name in seen_customer_locations or (loc_key_id and loc_key_id in seen_customer_locations):
                continue
            seen_customer_locations.add(loc_key_name)
            if loc_key_id:
                seen_customer_locations.add(loc_key_id)

            loc_strength = 0
            loc_base = Decimal('0.00')
            for l in loc_info['lines']:
                qty = int(l.quantity or 0)
                rate = Decimal(str(l.client_rate or 0))
                loc_strength += qty
                loc_base += (Decimal(str(qty)) * rate)

            cloc = next((l.location for l in loc_info['lines'] if l.location), None)
            fa_per_guard = (
                Decimal(str(cloc.food_allowance))
                if (cloc and getattr(cloc, 'food_allowance', None) is not None)
                else Decimal('0.00')
            )

            loc_sc = Decimal(str(loc_strength)) * sc_per_guard
            loc_fa = Decimal(str(loc_strength)) * fa_per_guard

            total_strength += loc_strength
            total_base += loc_base
            total_sc += loc_sc
            total_fa += loc_fa
            locations_count += 1

    monthly_sale = (total_base + total_sc + total_fa).quantize(Decimal('0.01'))
    return {
        'monthly_sale': float(monthly_sale),
        'base_sale': float(total_base.quantize(Decimal('0.01'))),
        'service_charges': float(total_sc.quantize(Decimal('0.01'))),
        'food_allowance': float(total_fa.quantize(Decimal('0.01'))),
        'strength': total_strength,
        'locations_count': locations_count,
    }
