"""Group only the models and actions exposed by Django's admin site."""

from django import template
from django.utils.translation import gettext_lazy as _

register = template.Library()

SECTIONS = (
    (_("Fleet and journal"), ("Machine", "Equipment", "LogEntry")),
    (_("Business contacts"), ("Counterparty", "ContactPerson")),
    (_("Models and types"), ("MachineModel", "EquipmentType")),
)


@register.simple_tag
def admin_sections(app_list):
    for app in app_list:
        if app["app_label"] != "core":
            yield app["name"], app["models"]
            continue
        remaining = {model["object_name"]: model for model in app["models"]}
        for title, names in SECTIONS:
            models = [remaining.pop(name) for name in names if name in remaining]
            if models:
                yield title, models
        if remaining:
            yield app["name"], remaining.values()
