from django.db import models
from django.conf import settings
from erp_core.models import BaseModel


class Notification(BaseModel):
    MODULE_CHOICES = (
        ('OPERATIONS', 'Operations'),
        ('HR', 'Human Resources'),
        ('FINANCE', 'Finance & Billing'),
        ('INVENTORY', 'Stores & Inventory'),
        ('CRM', 'Clients & CRM'),
        ('SYSTEM', 'System & Security'),
    )

    SEVERITY_CHOICES = (
        ('INFO', 'Info'),
        ('SUCCESS', 'Success'),
        ('WARNING', 'Warning'),
        ('CRITICAL', 'Critical'),
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
        db_index=True
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    module = models.CharField(max_length=30, choices=MODULE_CHOICES, default='SYSTEM', db_index=True)
    severity = models.CharField(max_length=20, choices=SEVERITY_CHOICES, default='INFO', db_index=True)
    action_url = models.CharField(max_length=500, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    source_id = models.CharField(
        max_length=150,
        blank=True,
        default='',
        db_index=True,
        help_text="Unique event or entity key to prevent duplicate notifications"
    )
    is_read = models.BooleanField(default=False, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read', '-created_at']),
            models.Index(fields=['company', 'module', '-created_at']),
            models.Index(fields=['user', 'source_id']),
        ]

    def __str__(self):
        return f"[{self.module}][{self.severity}] {self.user.username}: {self.title}"
