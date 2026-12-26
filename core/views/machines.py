from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q, Subquery, Value
from django.db.models.functions import Concat, Trim
from django.shortcuts import get_object_or_404, render

from ..forms.directory import MachineFilterForm
from ..models import Equipment, IssueStatus, LogEntry, LogKind, Machine
from .directory import filter_last_contact, list_context, match_serial, match_words


@login_required
@permission_required("core.view_machine", raise_exception=True)
def machine_list(request):
    form = MachineFilterForm(request.GET)
    form.is_valid()
    machines = _machine_queryset(form.cleaned_data)
    context = list_context(request, machines, form, "machines", {
        "machine": ("model__name", "factory_number"), "number": ("factory_number", "model__name"),
        "owner": ("current_owner__name", "model__name", "factory_number"),
        "region": ("current_owner__region", "model__name", "factory_number"),
        "issues": ("open_issues", "model__name", "factory_number"),
        "contact": ("last_contact_at", "model__name", "factory_number"),
    }, "machine")
    return render(request, "core/machines/list.html", context)


def _machine_queryset(filters):
    machines = Machine.objects.select_related("model", "current_owner").annotate(
        open_issues=Count("log_entries", filter=Q(log_entries__issue_status=IssueStatus.OPEN))
    )
    installed = Equipment.objects.filter(current_machine=OuterRef("pk"))
    for term in filters.get("q", "").split():
        matching_equipment = installed.filter(
            match_serial("serial_number", term) | match_words("type__name", term)
        )
        machines = machines.filter(
            Q(factory_number__icontains=term)
            | match_words("model__name", term)
            | match_words("current_owner__name", term)
            | match_words("current_owner__region", term)
            | Q(Exists(matching_equipment))
        )
    if filters.get("status"):
        machines = machines.filter(status=filters["status"])
    if filters.get("model"):
        machines = machines.filter(model=filters["model"])
    if filters.get("owner") == "unassigned":
        machines = machines.filter(current_owner__isnull=True)
    elif filters.get("owner"):
        machines = machines.filter(current_owner_id=filters["owner"])
    if filters.get("region"):
        machines = machines.filter(current_owner__region=filters["region"])
    if filters.get("issues"):
        if filters["issues"] == "yes":
            machines = machines.filter(open_issues__gt=0)
        else:
            machines = machines.filter(open_issues=0)
    if filters.get("equipment") == "yes":
        machines = machines.filter(Exists(installed))
    elif filters.get("equipment") == "no":
        machines = machines.filter(~Exists(installed))
    if filters.get("equipment_type"):
        machines = machines.filter(Exists(installed.filter(type=filters["equipment_type"])))
    return filter_last_contact(machines, filters)


@login_required
@permission_required(("core.view_machine", "core.view_logentry", "core.view_contactperson"), raise_exception=True)
def machine_detail(request, pk):
    machine = get_object_or_404(Machine.objects.select_related("model", "current_owner"), pk=pk)
    recent = request.session.get("recent_machines", [])
    request.session["recent_machines"] = [pk] + [item for item in recent if item != pk][:4]
    kind = request.GET.get("kind", "")
    entries = machine.log_entries.select_related(
        "author", "contact", "equipment__type", "new_owner", "resolved_by"
    ).prefetch_related("resolved_issues", "attachments")
    if kind not in LogKind.values:
        kind = ""
    if kind:
        entries = entries.filter(kind=kind)
    installations = LogEntry.objects.filter(
        equipment=OuterRef("pk"), machine=machine, kind=LogKind.EQUIPMENT_INSTALL
    ).order_by("-event_date", "-created_at")
    installed = machine.installed_equipment.select_related("type").annotate(
        installed_on=Subquery(installations.values("event_date")[:1]),
        installed_by=Subquery(
            installations.annotate(
                name=Trim(Concat("author__first_name", Value(" "), "author__last_name"))
            ).values("name")[:1]
        ),
    )
    present_kinds = set(machine.log_entries.values_list("kind", flat=True).distinct())
    context = {
        "machine": machine,
        "favorite": request.user.favorite_machines.filter(pk=pk).exists(),
        "contacts": machine.current_owner.contacts.filter(is_active=True) if machine.current_owner else [],
        "installed": installed,
        "open_issues": machine.log_entries.filter(issue_status=IssueStatus.OPEN).defer("text"),
        "page": Paginator(entries, 30).get_page(request.GET.get("page")),
        "kind_filter": [(value, label) for value, label in LogKind.choices if value in present_kinds],
        "selected_kind": kind,
        "selected_kind_label": LogKind(kind).label if kind else "",
    }
    return render(request, "core/machines/detail.html", context)
