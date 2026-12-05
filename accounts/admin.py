from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ('username', 'email', 'role', 'is_active', 'date_joined')
    list_filter = ('role', 'is_active')
    actions = ['deactivate_users']
    fieldsets = DjangoUserAdmin.fieldsets + (
        ('SecondChance', {'fields': ('role', 'contact_number')}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ('SecondChance', {'fields': ('email', 'role', 'contact_number')}),
    )

    def has_delete_permission(self, request, obj=None):
        """A user who added inmates, stage records, behavior reports or checklist updates must be deactivated, not deleted.

        Inmate.created_by and ProgressRecord.recorded_by use on_delete=PROTECT so
        records never lose their owner. Hiding Delete here (instead of showing a
        "cannot delete" error page) gives admins the supported path: Deactivate.
        """
        if obj is not None and (
            obj.inmates.exists()
            or obj.progress_records.exists()
            or obj.behavior_reports.exists()
            or obj.checklist_updates.exists()
        ):
            return False
        return super().has_delete_permission(request, obj)

    @admin.action(description='Deactivate selected users (their records are kept)')
    def deactivate_users(self, request, queryset):
        updated = queryset.exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(request, f'{updated} user(s) deactivated.', messages.SUCCESS)
