from django.contrib import admin

from .models import AuditLog, BehaviorReport, Inmate, ProgressRecord


@admin.register(Inmate)
class InmateAdmin(admin.ModelAdmin):
    list_display = ('inmate_number', 'last_name', 'first_name', 'status', 'created_by', 'created_at')
    list_filter = ('status',)
    search_fields = ('inmate_number', 'first_name', 'last_name')


@admin.register(ProgressRecord)
class ProgressRecordAdmin(admin.ModelAdmin):
    list_display = ('inmate', 'stage', 'status', 'hours_completed', 'completed_on', 'recorded_by')
    list_filter = ('stage', 'status')


@admin.register(BehaviorReport)
class BehaviorReportAdmin(admin.ModelAdmin):
    list_display = ('inmate', 'category', 'report_date', 'summary', 'reported_by')
    list_filter = ('category',)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Read-only: history must not be rewritten from the admin site."""

    list_display = ('created_at', 'username', 'action', 'object_type', 'object_repr')
    list_filter = ('action', 'object_type')
    search_fields = ('username', 'object_repr', 'detail')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
