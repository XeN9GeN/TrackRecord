from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    ContactPerson,
    Counterparty,
    Equipment,
    EquipmentType,
    LogEntry,
    Machine,
    MachineModel,
)
from .roles import ENGINEER

admin.site.site_header = _("TrackRecord administration")
admin.site.site_title = "TrackRecord"
admin.site.index_title = _("Administration")

admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Let ordinary administrators maintain users without granting privileges."""

    readonly_fields = ("last_login", "date_joined")

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if request.user.is_superuser:
            return fields
        return (*fields, "is_staff", "is_superuser", "user_permissions")

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "groups" and not request.user.is_superuser:
            kwargs["queryset"] = db_field.remote_field.model.objects.filter(name=ENGINEER)
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def has_change_permission(self, request, obj=None):
        if not super().has_change_permission(request, obj):
            return False
        if request.user.is_superuser or obj is None:
            return True
        # Password resets and account edits must not grant control of privileged users.
        return not (
            obj.is_staff or obj.is_superuser or obj.user_permissions.exists()
            or obj.groups.exclude(name=ENGINEER).exists()
        )


class StateHistoryAdmin(SimpleHistoryAdmin):
    """Keep state history inspectable; all state changes require a log entry."""

    def revert_disabled(self, request, obj=None):
        return True

    def history_form_view(self, request, object_id, version_id, extra_context=None):
        # Hiding the revert button alone does not prevent a crafted POST.
        if request.method == "POST":
            raise PermissionDenied
        return super().history_form_view(request, object_id, version_id, extra_context)


class ContactPersonInline(admin.StackedInline):
    model = ContactPerson
    extra = 0
    fields = ["full_name", "position", "phones", "email", "is_active"]


@admin.register(Counterparty)
class CounterpartyAdmin(SimpleHistoryAdmin):
    list_display = ["name", "inn", "region", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name", "inn", "region"]
    search_help_text = _("Search by name, INN or region.")
    fieldsets = (
        (None, {"fields": ("name", "inn", "region", "notes")}),
        (_("Availability"), {
            "fields": ("is_active",),
            "description": _("Clear Active to retire a counterparty and keep its history."),
        }),
    )
    inlines = [ContactPersonInline]

    def has_delete_permission(self, request, obj=None):
        # Counterparties are deactivated, not deleted.
        return False


@admin.register(ContactPerson)
class ContactPersonAdmin(SimpleHistoryAdmin):
    list_display = ["full_name", "position", "counterparty", "phones", "email", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["full_name", "phones", "email", "counterparty__name"]
    search_help_text = _("Search by name, phone, email or counterparty.")
    list_select_related = ("counterparty",)
    autocomplete_fields = ["counterparty"]


@admin.register(MachineModel)
class MachineModelAdmin(SimpleHistoryAdmin):
    list_display = ["name", "manufacturer"]
    search_fields = ["name", "manufacturer"]


@admin.register(EquipmentType)
class EquipmentTypeAdmin(SimpleHistoryAdmin):
    search_fields = ["name"]


@admin.register(Machine)
class MachineAdmin(StateHistoryAdmin):
    list_display = ["__str__", "current_owner", "status", "last_contact_at"]
    list_filter = ["status", "model"]
    search_fields = ["factory_number", "model__name", "current_owner__name"]
    list_select_related = ("model", "current_owner")
    search_help_text = _("Search by factory number, model or owner.")
    autocomplete_fields = ["model"]
    fieldsets = (
        (_("Machine identification"), {
            "fields": ("model", "factory_number"),
            "description": _("The model and factory number are fixed after creation."),
        }),
        (_("Current state"), {
            "fields": ("current_owner", "status", "last_contact_at", "created_at"),
            "description": _("Change the owner or status by adding a journal entry."),
        }),
    )
    # Owner and status are changed only by log entries (ADR-0002).
    readonly_fields = ["current_owner", "status", "last_contact_at", "created_at"]

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return self.readonly_fields
        # Model and factory number never change during the machine's life.
        return ["model", "factory_number", *self.readonly_fields]


@admin.register(Equipment)
class EquipmentAdmin(StateHistoryAdmin):
    list_display = ["__str__", "production_year", "software_version", "state", "current_machine"]
    list_filter = ["state", "type"]
    search_fields = ["serial_number", "type__name", "software_version", "current_machine__factory_number"]
    search_help_text = _("Search by serial number, type, software version or machine number.")
    list_select_related = ("type", "current_machine__model")
    autocomplete_fields = ["type"]
    fieldsets = (
        (_("Equipment identification"), {"fields": ("type", "serial_number", "production_year")}),
        (_("Current state"), {
            "fields": ("state", "current_machine", "software_version"),
            "description": _("Record installation, removal, write-off and software changes in the journal."),
        }),
    )
    # State, location and software version are changed only by log entries (ADR-0002).
    readonly_fields = ["state", "current_machine", "software_version"]


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    """Read-only: entries are created and amended in the application, never deleted (ADR-0002)."""

    list_display = ["event_date", "kind", "title", "machine", "author", "issue_status"]
    list_filter = ["kind", "issue_status", "source"]
    search_fields = ["title", "machine__factory_number", "author__username"]
    search_help_text = _("Search by title, machine number or author username.")
    list_select_related = ("machine__model", "author")
    date_hierarchy = "event_date"
    exclude = ["search_vector"]
    readonly_fields = ["entry_history"]

    @admin.display(description=_("Previous versions"))
    def entry_history(self, obj):
        return format_html(
            '<a href="{}#previous-versions">{}</a>',
            reverse("core:log_entry_detail", args=[obj.pk]),
            _("Previous versions"),
        )

    def get_readonly_fields(self, request, obj=None):
        if not request.user.has_perm("core.view_logentryrevision"):
            return ()
        return self.readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
