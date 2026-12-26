from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from ..forms.directory import EquipmentFilterForm
from ..forms.log_entries import EquipmentWriteOffForm
from ..models import Equipment, EquipmentState, LogEntry, LogKind
from ..services import create_log_entry
from .directory import list_context, match_serial, match_words


@login_required
@permission_required("core.view_equipment", raise_exception=True)
def equipment_list(request):
    form = EquipmentFilterForm(request.GET)
    form.is_valid()
    equipment = _equipment_queryset(form.cleaned_data)
    context = list_context(request, equipment, form, "equipment", {
        "type": ("type__name", "serial_number"), "serial": ("serial_number", "type__name"),
        "year": ("production_year", "type__name", "serial_number"),
        "software": ("software_version", "type__name", "serial_number"),
        "state": ("state", "type__name", "serial_number"),
        "machine": ("current_machine__model__name", "current_machine__factory_number", "serial_number"),
        "owner": ("current_machine__current_owner__name", "type__name", "serial_number"),
    }, "type")
    return render(request, "core/equipment/list.html", context)


def _equipment_queryset(filters):
    equipment = Equipment.objects.select_related("type", "current_machine__model", "current_machine__current_owner")
    for term in filters.get("q", "").split():
        equipment = equipment.filter(
            match_serial("serial_number", term)
            | match_words("type__name", term)
            | Q(current_machine__factory_number__icontains=term)
            | match_words("current_machine__model__name", term)
            | match_words("current_machine__current_owner__name", term)
        )
    if filters.get("state"):
        equipment = equipment.filter(state=filters["state"])
    if filters.get("type"):
        equipment = equipment.filter(type=filters["type"])
    if filters.get("machine"):
        equipment = equipment.filter(current_machine=filters["machine"])
    if filters.get("owner"):
        equipment = equipment.filter(current_machine__current_owner=filters["owner"])
    return equipment


@login_required
@permission_required(("core.view_equipment", "core.view_logentry"), raise_exception=True)
def equipment_detail(request, pk):
    equipment = get_object_or_404(
        Equipment.objects.select_related("type", "current_machine__model", "current_machine__current_owner"), pk=pk
    )
    kind = request.GET.get("kind", "")
    if kind not in LogEntry.EQUIPMENT_KINDS:
        kind = ""
    entries = equipment.log_entries.select_related(
        "machine__model", "author", "contact", "equipment__type", "new_owner", "resolved_by"
    ).prefetch_related("resolved_issues", "attachments").order_by("-event_date", "-created_at", "-pk")
    present_kinds = set(equipment.log_entries.values_list("kind", flat=True).distinct())
    if kind:
        entries = entries.filter(kind=kind)
    context = {
        "equipment": equipment,
        "page": Paginator(entries, 30).get_page(request.GET.get("page")),
        "kind_filter": [(value, label) for value, label in LogKind.choices if value in present_kinds],
        "selected_kind": kind,
        "selected_kind_label": LogKind(kind).label if kind else "",
        "can_write_off": equipment.state in (EquipmentState.IN_STOCK, EquipmentState.REMOVED),
    }
    return render(request, "core/equipment/detail.html", context)


@login_required
@permission_required(("core.view_equipment", "core.view_logentry", "core.add_logentry"), raise_exception=True)
def equipment_write_off(request, pk):
    equipment = get_object_or_404(
        Equipment.objects.select_related("type").filter(state__in=[EquipmentState.IN_STOCK, EquipmentState.REMOVED]),
        pk=pk,
    )
    form = EquipmentWriteOffForm(
        request.POST if request.method == "POST" else None, request.FILES or None,
    )
    if request.method == "POST" and form.is_valid():
        try:
            create_log_entry(
                author=request.user, equipment=equipment, kind=LogKind.EQUIPMENT_WRITE_OFF, **form.cleaned_data
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, _("Entry added."))
            return redirect("core:equipment_detail", pk=equipment.pk)
    return render(request, "core/equipment/write_off.html", {"equipment": equipment, "form": form})
