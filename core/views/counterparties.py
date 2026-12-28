from django.contrib.auth.decorators import login_required, permission_required
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, render

from ..forms.directory import CounterpartyFilterForm
from ..models import Counterparty, IssueStatus
from .directory import filter_last_contact, list_context, search_counterparties


@login_required
@permission_required("core.view_counterparty", raise_exception=True)
def counterparty_list(request):
    form = CounterpartyFilterForm(request.GET)
    form.is_valid()
    counterparties = _counterparty_queryset(form.cleaned_data)
    context = list_context(request, counterparties, form, "counterparties", {
        "name": ("name",), "inn": ("inn", "name"), "region": ("region", "name"),
        "machines": ("machine_count", "name"), "contacts": ("active_contact_count", "name"),
        "contact": ("last_contact_at", "name"),
    }, "name")
    return render(request, "core/counterparties/list.html", context)


def _counterparty_queryset(filters):
    counterparties = Counterparty.objects.defer("notes").annotate(
        machine_count=Count("machines", distinct=True),
        active_contact_count=Count("contacts", filter=Q(contacts__is_active=True), distinct=True),
        last_contact_at=Max("machines__last_contact_at"),
    )
    counterparties = search_counterparties(counterparties, filters.get("q", ""))
    if filters.get("activity"):
        counterparties = counterparties.filter(is_active=filters["activity"] == "active")
    if filters.get("region"):
        counterparties = counterparties.filter(region=filters["region"])
    if filters.get("machines"):
        if filters["machines"] == "yes":
            counterparties = counterparties.filter(machine_count__gt=0)
        else:
            counterparties = counterparties.filter(machine_count=0)
    if filters.get("contacts"):
        if filters["contacts"] == "yes":
            counterparties = counterparties.filter(active_contact_count__gt=0)
        else:
            counterparties = counterparties.filter(active_contact_count=0)
    return filter_last_contact(counterparties, filters)


@login_required
@permission_required(("core.view_counterparty", "core.view_contactperson"), raise_exception=True)
def counterparty_detail(request, pk):
    counterparty = get_object_or_404(Counterparty, pk=pk)
    machines = (
        counterparty.machines.select_related("model")
        .annotate(open_issues=Count("log_entries", filter=Q(log_entries__issue_status=IssueStatus.OPEN)))
        .order_by("model__name", "factory_number")
    )
    context = {
        "counterparty": counterparty,
        "contacts": counterparty.contacts.filter(is_active=True),
        "machines": machines,
    }
    return render(request, "core/counterparties/detail.html", context)
