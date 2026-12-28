from django.urls import path

from .views import activity, attachments, counterparties, equipment, log_entries, machines

app_name = "core"

urlpatterns = [
    path("overview/", activity.overview, name="overview"),
    path("feed/", activity.activity, name="feed"),
    path("issues/", activity.activity, {"issues": True}, name="issues"),
    path("machines/<int:pk>/favorite/", activity.favorite, name="favorite"),
    path("entries/new/", activity.choose_machine, name="choose_machine"),
    path("entries/new/machines/", activity.machine_options, name="machine_options"),
    path("", machines.machine_list, name="home"),
    path("equipment/", equipment.equipment_list, name="equipment_list"),
    path("equipment/<int:pk>/", equipment.equipment_detail, name="equipment_detail"),
    path("equipment/<int:pk>/write-off/", equipment.equipment_write_off, name="equipment_write_off"),
    path("counterparties/", counterparties.counterparty_list, name="counterparty_list"),
    path("counterparties/<int:pk>/", counterparties.counterparty_detail, name="counterparty_detail"),
    path("machines/<int:pk>/", machines.machine_detail, name="machine_detail"),
    path("machines/<int:machine_pk>/entries/new/", log_entries.log_entry_create, name="log_entry_create"),
    path("machines/<int:machine_pk>/entries/new/options/<str:field>/", log_entries.log_entry_options,
         name="log_entry_options"),
    path("entries/<int:pk>/", log_entries.log_entry_detail, name="log_entry_detail"),
    path("attachments/<int:pk>/", attachments.attachment_download, name="attachment_download"),
    path("attachments/<int:pk>/preview/", attachments.attachment_download, {"preview": True}, name="attachment_preview"),
    path("entries/<int:pk>/edit/", log_entries.log_entry_amend, name="log_entry_amend"),
]
