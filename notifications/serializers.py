from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    module_display = serializers.CharField(source='get_module_display', read_only=True)
    severity_display = serializers.CharField(source='get_severity_display', read_only=True)

    class Meta:
        model = Notification
        fields = [
            'id', 'company', 'user', 'title', 'message',
            'module', 'module_display', 'severity', 'severity_display',
            'action_url', 'metadata', 'source_id', 'is_read',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at']
