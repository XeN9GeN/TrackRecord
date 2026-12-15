from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import F, Q
from django.utils import timezone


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
