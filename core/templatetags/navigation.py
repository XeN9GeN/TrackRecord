"""Build both menus from the same authorized links for this request."""

from django import template
from django.utils.translation import gettext_lazy as _

from core.roles import CREATE_ENTRY, READ_ACTIVITY

register = template.Library()


@register.simple_tag
def workspace_navigation(user, route):
    if not user.is_authenticated:
        return {}

    def link(name, icon, label, *children, short=None):
        current = "page" if route == name else "location" if route in children else ""
        return {
            "view": f"core:{name}",
            "icon": icon,
            "label": label,
            "short": short or label,
            "current": current,
        }

    main = []
    tabs = []
    if user.has_perm("core.view_machine"):
        machines = link("home", "machines", _("Machines"), "machine_detail", "choose_machine", "log_entry_create")
        if user.has_perms(READ_ACTIVITY):
            overview = link("overview", "overview", _("Overview"))
            feed = link("feed", "feed", _("Event feed"), "log_entry_detail", "log_entry_amend", short=_("Feed"))
            issues = link("issues", "issues", _("Open issues"), short=_("Issues"))
            main.extend([overview, feed, issues])
            tabs = [overview, machines, feed, issues]
        main.append(machines)
    if user.has_perm("core.view_counterparty"):
        main.append(link("counterparty_list", "partners", _("Counterparties"), "counterparty_detail"))
    if user.has_perm("core.view_equipment"):
        main.append(link("equipment_list", "equipment", _("Equipment"), "equipment_detail", "equipment_write_off"))

    return {"main": main, "tabs": tabs, "can_create": user.has_perms(CREATE_ENTRY)}
