from datetime import timedelta

from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from ..forms.activity import ActivityFilter, IssueFilter, MachinePicker
from ..models import IssueStatus, LogEntry, Machine, MachineStatus
from ..roles import CREATE_ENTRY, READ_ACTIVITY
from .directory import filter_last_contact, list_context, match_serial, match_words, search_machines, search_option_ids


def _entries():
    return LogEntry.objects.select_related(
        "machine__model", "machine__current_owner", "equipment__type", "author",
    ).defer("text", "search_vector")


@login_required
@permission_required(READ_ACTIVITY, raise_exception=True)
def overview(request):
    today = timezone.localdate()
    entries = _entries()
    issues = entries.filter(issue_status=IssueStatus.OPEN)
    machines = Machine.objects.all()
    recent = request.session.get("recent_machines", [])
    lookup = machines.select_related("model").in_bulk(recent)
    return render(request, "core/dashboard/overview.html", {
        "totals": machines.aggregate(
            machines=Count("pk"), repairs=Count("pk", filter=Q(status=MachineStatus.UNDER_REPAIR)),
            unassigned=Count("pk", filter=Q(current_owner=None)),
        ),
        "overdue": filter_last_contact(machines, {"contact": "overdue"}).count(),
        "issue_count": issues.count(),
        "old_count": issues.filter(event_date__lt=today - timedelta(days=30)).count(),
        "entries": entries.order_by("-created_at", "-pk")[:8],
        "favorites": request.user.favorite_machines.select_related("model"),
        "recent": [lookup[pk] for pk in recent if pk in lookup],
    })


@login_required
@permission_required(READ_ACTIVITY, raise_exception=True)
def activity(request, issues=False):
    entries = _entries()
    today = timezone.localdate()
    form = IssueFilter(request.GET) if issues else ActivityFilter(request.GET)
    if not form.is_valid():
        entries = entries.none()
    filters = form.cleaned_data
    if issues:
        entries = entries.filter(issue_status=IssueStatus.OPEN)
        if filters.get("age"):
            entries = entries.filter(event_date__lt=today - timedelta(days=int(filters["age"])))
    elif filters.get("kind"):
        entries = entries.filter(kind=filters["kind"])
    for key, lookup in (("start", "event_date__gte"), ("end", "event_date__lte"), ("author", "author")):
        if filters.get(key):
            entries = entries.filter(**{lookup: filters[key]})
    for term in filters.get("q", "").split():
        entries = entries.filter(
            match_words("title", term) | Q(machine__factory_number__icontains=term)
            | match_words("machine__model__name", term) | match_words("machine__current_owner__name", term)
            | match_serial("equipment__serial_number", term)
        )
    context = list_context(request, entries, form, "entries", {
        "recorded": ("created_at", "pk"), "event": ("event_date", "pk"),
    }, "event" if issues else "recorded", default_direction="asc" if issues else "desc")
    context["issues"] = issues
    if issues:
        for entry in context["entries"]:
            entry.days_open = (today - entry.event_date).days
    return render(request, "core/dashboard/activity.html", context)


@login_required
@permission_required(READ_ACTIVITY, raise_exception=True)
@require_POST
def favorite(request, pk):
    machine = get_object_or_404(Machine, pk=pk)
    if request.POST.get("save") == "1":
        request.user.favorite_machines.add(machine)
    else:
        request.user.favorite_machines.remove(machine)
    return redirect("core:machine_detail", pk=pk)


@login_required
@permission_required(CREATE_ENTRY, raise_exception=True)
def choose_machine(request):
    form = MachinePicker(request.GET or None)
    if form.is_valid():
        return redirect("core:log_entry_create", machine_pk=form.cleaned_data["machine"].pk)
    return render(request, "core/journal/choose_machine.html", {"form": form})


@login_required
@permission_required(CREATE_ENTRY, raise_exception=True)
@require_GET
def machine_options(request):
    return search_option_ids(request, MachinePicker().fields["machine"].queryset, search_machines)
