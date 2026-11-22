import logging
from django.db.models.signals import post_save
from django.dispatch import receiver

logger = logging.getLogger(__name__)


def register_notification_signals():
    """Connects model lifecycle signals for real-time notification dispatch."""
    try:
        from billing.models import ClientInvoice
        from operations.models import TemporaryServiceRequest
        from hrm.models import Employee
        from crm.models import CRMEntity
        from .services import notify_module

        @receiver(post_save, sender=ClientInvoice, dispatch_uid="notify_client_invoice_created")
        def on_client_invoice_saved(sender, instance, created, **kwargs):
            if created and instance.company:
                try:
                    client_name = instance.client.name if instance.client else "Client"
                    inv_num = instance.invoice_number or f"INV-{str(instance.id)[:6]}"
                    amount = f"PKR {instance.grand_total:,.2f}" if instance.grand_total is not None else "PKR 0.00"
                    notify_module(
                        company=instance.company,
                        module='FINANCE',
                        title=f"New Invoice Generated: {inv_num}",
                        message=f"Sales tax invoice {inv_num} for {client_name} ({amount}) has been generated.",
                        severity='SUCCESS',
                        action_url='/accounting',
                        metadata={'invoice_id': str(instance.id), 'amount': float(instance.grand_total or 0)},
                        source_id=f"fin_inv_{instance.id}_created"
                    )
                except Exception as e:
                    logger.debug("ClientInvoice signal error: %s", e)

        @receiver(post_save, sender=TemporaryServiceRequest, dispatch_uid="notify_tsr_saved")
        def on_tsr_saved(sender, instance, created, **kwargs):
            if created and instance.company:
                try:
                    client_name = instance.crm_entity.name if instance.crm_entity else (instance.site_name or "Client")
                    ref = instance.reference_number or f"TSR-{str(instance.id)[:6]}"
                    notify_module(
                        company=instance.company,
                        module='OPERATIONS',
                        title=f"New Temporary Service: {client_name}",
                        message=f"TSR [{ref}] logged for {client_name} - {instance.site_name}. Requirements active.",
                        severity='INFO',
                        action_url='/monthly-muster',
                        metadata={'tsr_id': str(instance.id)},
                        source_id=f"op_tsr_{instance.id}_created"
                    )
                except Exception as e:
                    logger.debug("TSR signal error: %s", e)

        @receiver(post_save, sender=Employee, dispatch_uid="notify_employee_saved")
        def on_employee_saved(sender, instance, created, **kwargs):
            if created and instance.company:
                try:
                    full_name = f"{instance.first_name} {instance.last_name}".strip()
                    code = instance.employee_code or "EMP"
                    notify_module(
                        company=instance.company,
                        module='HR',
                        title=f"New Employee Enrolled: {full_name}",
                        message=f"Employee {full_name} ({code}) has been registered in the HR workforce directory.",
                        severity='INFO',
                        action_url='/team',
                        metadata={'employee_id': str(instance.id), 'code': code},
                        source_id=f"hr_emp_{instance.id}_created"
                    )
                except Exception as e:
                    logger.debug("Employee signal error: %s", e)

        @receiver(post_save, sender=CRMEntity, dispatch_uid="notify_crm_entity_saved")
        def on_crm_entity_saved(sender, instance, created, **kwargs):
            if created and instance.company:
                try:
                    notify_module(
                        company=instance.company,
                        module='CRM',
                        title=f"New Client Account: {instance.name}",
                        message=f"New client '{instance.name}' registered. Service proposals and costing ready.",
                        severity='INFO',
                        action_url='/crm',
                        metadata={'client_id': str(instance.id)},
                        source_id=f"crm_entity_{instance.id}_created"
                    )
                except Exception as e:
                    logger.debug("CRMEntity signal error: %s", e)

        logger.info("Notification signals registered successfully.")
    except Exception as e:
        logger.error("Failed to register notification signals: %s", e)
