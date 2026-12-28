from django import forms
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from ..models import LogKind, Machine
from .directory import DirectoryFilterForm


class MachinePicker(DirectoryFilterForm):
    q = direction = per_page = None
    searchable_filter_names = ("machine",)
    machine = forms.ModelChoiceField(label=_("Machine"), queryset=Machine.objects.select_related("model"))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["machine"].widget.attrs["data-search-url"] = reverse("core:machine_options")


class AuthorField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.get_full_name() or obj.get_username()


class ActivityFilter(DirectoryFilterForm):
    primary_filter_names = ("kind", "author", "start", "end")
    searchable_filter_names = ("author",)
    kind = forms.ChoiceField(label=_("Kind"), required=False, choices=[("", _("All kinds")), *LogKind.choices])
    author = AuthorField(
        label=_("Author"), required=False, empty_label=_("All authors"),
        queryset=get_user_model().objects.filter(log_entries__isnull=False).distinct().order_by("username"),
    )
    start = forms.DateField(label=_("Event date from"), required=False,
                            widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    end = forms.DateField(label=_("Event date through"), required=False,
                          widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    sort = forms.ChoiceField(label=_("Sort by"), required=False,
                             choices=[("recorded", _("Recorded at")), ("event", _("Event date"))])
    direction = forms.ChoiceField(label=_("Direction"), required=False,
                                  choices=[("desc", _("Descending")), ("asc", _("Ascending"))])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["q"].widget.attrs["placeholder"] = _("Title, machine, owner or serial number")

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["start"] > data["end"]:
            raise forms.ValidationError(_("Check the event date range."))
        return data


class IssueFilter(ActivityFilter):
    primary_filter_names = ("age", "author", "start", "end")
    kind = None
    age = forms.ChoiceField(label=_("Time open"), required=False,
                            choices=[("", _("Any duration")), ("30", _("Over 30 days")), ("90", _("Over 90 days"))])
    sort = forms.ChoiceField(label=_("Sort by"), required=False,
                             choices=[("event", _("Event date")), ("recorded", _("Recorded at"))])
    direction = forms.ChoiceField(label=_("Direction"), required=False,
                                  choices=[("asc", _("Ascending")), ("desc", _("Descending"))])
