from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from ..forms.log_entries import FORM_KINDS, AmendLogEntryForm, LogEntryForm
from ..models import LogEntry, LogKind, Machine
from ..roles import CREATE_ENTRY
from ..services import amend_log_entry, can_amend, create_log_entry
from .directory import search_contacts, search_counterparties, search_equipment, search_option_ids

OPTION_SEARCHES = {
    "contact": search_contacts,
    "equipment": search_equipment,
    "new_owner": search_counterparties,
}


@login_required
@permission_required(CREATE_ENTRY, raise_exception=True)
@require_GET
def log_entry_options(request, machine_pk, field):
    kind = request.GET.get("kind", "")
    if kind not in FORM_KINDS or field not in OPTION_SEARCHES:
        raise Http404
    machine = get_object_or_404(Machine, pk=machine_pk)
    form = LogEntryForm(machine=machine, kind=LogKind(kind))
    if field not in form.fields:
        raise Http404
    return search_option_ids(request, form.fields[field].queryset, OPTION_SEARCHES[field])


@login_required
@permission_required(CREATE_ENTRY, raise_exception=True)
def log_entry_create(request, machine_pk):
    machine = get_object_or_404(Machine.objects.select_related("model", "current_owner"), pk=machine_pk)
    kind = request.GET.get("kind", "")
    if kind not in FORM_KINDS:
        return render(request, "core/journal/kind.html", {"machine": machine, "form_kinds": FORM_KINDS})
    kind = LogKind(kind)
    form = LogEntryForm(
        request.POST if request.method == "POST" else None, request.FILES or None, machine=machine, kind=kind,
    )
    if not form.is_bound and kind == LogKind.MAINTENANCE and request.GET.get("issue"):
        form.initial["resolves"] = [request.GET["issue"]]
    if request.method == "POST" and form.is_valid():
        try:
            create_log_entry(author=request.user, machine=machine, kind=kind, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, _("Entry added."))
            return redirect("core:machine_detail", pk=machine.pk)
    return render(request, "core/journal/form.html", {"machine": machine, "form": form, "kind": kind})


@login_required
@permission_required("core.view_logentry", raise_exception=True)
def log_entry_detail(request, pk):
    entry = get_object_or_404(
        LogEntry.objects.select_related("machine__model", "author", "contact", "equipment__type", "new_owner"),
        pk=pk,
    )
    revisions = None
    if request.user.has_perm("core.view_logentryrevision"):
        history = entry.revisions.select_related("edited_by").order_by("-edited_at", "-pk")
        revisions = Paginator(history, 10).get_page(request.GET.get("page"))
    context = {
        "entry": entry,
        "revisions": revisions,
        "can_amend": can_amend(request.user, entry),
    }
    return render(request, "core/journal/detail.html", context)


@login_required
@permission_required("core.view_logentry", raise_exception=True)
def log_entry_amend(request, pk):
    entry = get_object_or_404(LogEntry.objects.select_related("machine__model"), pk=pk)
    if not can_amend(request.user, entry):
        raise PermissionDenied
    form = AmendLogEntryForm(
        request.POST if request.method == "POST" else None, request.FILES or None,
        initial={"title": entry.title, "text": entry.text},
    )
    if request.method == "POST" and form.is_valid():
        try:
            changed = amend_log_entry(entry, editor=request.user, **form.cleaned_data)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            if changed:
                messages.success(request, _("Entry updated."))
            return redirect("core:log_entry_detail", pk=entry.pk)
    return render(request, "core/journal/amend.html", {"entry": entry, "form": form})
