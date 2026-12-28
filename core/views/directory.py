from datetime import timedelta

from django.contrib.postgres.search import TrigramSimilarity, TrigramStrictWordSimilarity
from django.core.paginator import Paginator
from django.db.models import Exists, F, OuterRef, Q
from django.db.models.lookups import GreaterThanOrEqual
from django.http import JsonResponse
from django.utils import timezone

from ..models import ContactPerson, Equipment, Machine


def match_words(field, term):
    """Match substrings and allow typos within individual words of longer names."""
    match = Q(**{f"{field}__icontains": term})
    if len(term) >= 5 and term.isalpha():
        match |= Q(GreaterThanOrEqual(TrigramStrictWordSimilarity(term, field), 0.4))
    return match


def match_serial(field, term):
    """Compare the whole serial, keeping short codes and numeric searches literal."""
    match = Q(**{f"{field}__icontains": term})
    if sum(c.isalnum() for c in term) >= 7 and any(c.isalpha() for c in term):
        match |= Q(GreaterThanOrEqual(TrigramSimilarity(field, term), 0.5))
    return match


def search_machines(machines, query):
    installed = Equipment.objects.filter(current_machine=OuterRef("pk"))
    for term in query.split():
        matching_equipment = installed.filter(match_serial("serial_number", term) | match_words("type__name", term))
        machines = machines.filter(
            Q(factory_number__icontains=term)
            | match_words("model__name", term)
            | match_words("current_owner__name", term)
            | match_words("current_owner__region", term)
            | Q(Exists(matching_equipment))
        )
    return machines


def search_equipment(equipment, query):
    for term in query.split():
        equipment = equipment.filter(
            match_serial("serial_number", term)
            | match_words("type__name", term)
            | Q(current_machine__factory_number__icontains=term)
            | match_words("current_machine__model__name", term)
            | match_words("current_machine__current_owner__name", term)
        )
    return equipment


def match_contact(term):
    return match_words("full_name", term) | Q(phones__icontains=term) | Q(email__icontains=term)


def search_contacts(contacts, query):
    for term in query.split():
        contacts = contacts.filter(match_contact(term))
    return contacts


def search_counterparties(counterparties, query):
    for term in query.split():
        contacts = ContactPerson.objects.filter(counterparty=OuterRef("pk"), is_active=True).filter(match_contact(term))
        machines = Machine.objects.filter(current_owner=OuterRef("pk")).filter(
            Q(factory_number__icontains=term) | match_words("model__name", term)
        )
        counterparties = counterparties.filter(
            match_words("name", term) | Q(inn__icontains=term) | match_words("region", term)
            | Q(Exists(contacts)) | Q(Exists(machines))
        )
    return counterparties


def search_option_ids(request, queryset, search):
    query = request.GET.get("q", "")[:255]
    matches = search(queryset, query).order_by()
    return JsonResponse({"ids": list(matches.values_list("pk", flat=True))})


def filter_last_contact(objects, filters):
    if filters.get("contact") == "never":
        objects = objects.filter(last_contact_at__isnull=True)
    elif filters.get("contact") == "overdue":
        cutoff = timezone.localdate() - timedelta(days=90)
        objects = objects.filter(Q(last_contact_at__date__lte=cutoff) | Q(last_contact_at__isnull=True))
    if filters.get("contact_from"):
        objects = objects.filter(last_contact_at__date__gte=filters["contact_from"])
    if filters.get("contact_to"):
        objects = objects.filter(last_contact_at__date__lte=filters["contact_to"])
    return objects


def list_context(request, objects, form, name, sort_fields, default_sort, default_direction="asc"):
    filters = form.cleaned_data
    fields = sort_fields[filters.get("sort") or default_sort]
    descending = (filters.get("direction") or default_direction) == "desc"
    ordering = [F(field).desc(nulls_last=True) if descending else F(field).asc(nulls_last=True) for field in fields]
    if "pk" not in fields:
        ordering.append("pk")
    page = Paginator(objects.order_by(*ordering), filters.get("per_page") or 25).get_page(request.GET.get("page"))
    active_filters = _build_active_filters(form, request.GET)
    additional_names = {field for _, names in form.additional_filter_groups for field in names}
    return {
        "filter_form": form, name: page.object_list, "query": filters.get("q", ""), "page": page,
        "active_filters": active_filters,
        "additional_filter_count": sum(item["name"] in additional_names for item in active_filters),
    }


def _build_active_filters(form, query_params):
    filters = form.cleaned_data
    active_filters = []
    for field in form:
        value = filters.get(field.name)
        if field.name in {"sort", "direction", "per_page"} or value in (None, ""):
            continue
        if hasattr(field.field, "queryset"):
            label = str(value)
        else:
            choices = {str(key): label for key, label in getattr(field.field, "choices", ())}
            label = choices.get(str(value), value)
        params = query_params.copy()
        params.pop(field.name, None)
        params.pop("page", None)
        active_filters.append({"name": field.name, "label": field.label, "value": label, "url": "?" + params.urlencode()})
    return active_filters
