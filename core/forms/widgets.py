from django.utils.translation import gettext_lazy as _


def searchable_select_attrs():
    return {
        "data-searchable-select": "true",
        "data-search-placeholder": _("Type to filter options"),
        "data-no-results": _("No matching options."),
        "data-open-label": _("Show options"),
    }
