from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.urls import reverse
from django.utils import timezone

from core.models import LogKind, MachineStatus
from core.roles import ENGINEER
from core.services import create_log_entry


def test_access(client, engineer, machine):
    for name in ("overview", "feed", "issues", "choose_machine"):
        url = reverse("core:" + name)
        client.logout()
        assert client.get(url).status_code == 302
        client.force_login(engineer)
        assert client.get(url).status_code == 403
    assert client.post(reverse("core:favorite", args=[machine.pk]), {"save": 1}).status_code == 403


def test_overview_and_issue_register(client_logged_in, engineer, machine, other_machine):
    today = timezone.localdate()

    def record(kind, days, **fields):
        return create_log_entry(author=engineer, machine=machine, kind=kind, title=f"Event {days}",
                                event_date=today - timedelta(days=days), **fields)

    old = record(LogKind.ISSUE, 31)
    recent = record(LogKind.ISSUE, 30)
    done = record(LogKind.ISSUE, 100)
    record(LogKind.MAINTENANCE, 5, resolves=[done])
    record(LogKind.STATUS_CHANGE, 2, new_status=MachineStatus.UNDER_REPAIR)
    latest = record(LogKind.REQUEST, 4)
    overview = client_logged_in.get(reverse("core:overview")).context
    assert overview["totals"] == {"machines": 2, "repairs": 1, "unassigned": 2}
    assert overview["overdue"] == overview["old_count"] == 1
    assert overview["issue_count"] == 2
    assert overview["entries"][0] == latest
    url = reverse("core:issues")
    response = client_logged_in.get(url)
    assert list(response.context["entries"]) == [old, recent]
    assert list(client_logged_in.get(url, {"age": 30}).context["entries"]) == [old]
    assert b"Event 100" not in response.content
    maintenance = reverse("core:log_entry_create", args=[machine.pk])
    form = client_logged_in.get(maintenance, {"kind": "maintenance", "issue": old.pk})
    selected = form.context["form"]["resolves"].value()
    assert list(map(int, selected)) == [old.pk]


def test_feed_filtering_and_standalone_writeoff(client_logged_in, engineer, equipment, machine):
    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    create_log_entry(author=engineer, machine=machine, kind=LogKind.ISSUE, title="Fault")
    author = User.objects.create_user("previous", is_active=False)
    entry = create_log_entry(author=author, equipment=equipment, kind=LogKind.EQUIPMENT_WRITE_OFF,
                             title="Retired", event_date=yesterday)
    url = reverse("core:feed")
    response = client_logged_in.get(url)
    assert reverse("core:equipment_detail", args=[equipment.pk]) in response.content.decode()
    assert response.context["entries"][0] == entry
    assert "text" in response.context["entries"][0].get_deferred_fields()
    for params in ({"author": author.pk}, {"start": yesterday, "end": yesterday},
                   {"kind": entry.kind}, {"q": "Retired C-1001"}):
        assert list(client_logged_in.get(url, params).context["entries"]) == [entry]
    bad = client_logged_in.get(url, {"start": today, "end": yesterday})
    assert bad.context["filter_form"].errors
    assert b'<details class="filter-settings" open>' in bad.content
    assert not bad.context["entries"]


def test_feed_pagination(client_logged_in, engineer, machine):
    for i in range(26):
        create_log_entry(author=engineer, machine=machine, kind=LogKind.REQUEST, title=f"Contact {i}")
    url = reverse("core:feed")
    assert b"kind=request&amp;page=2" in client_logged_in.get(url, {"kind": "request"}).content
    page = client_logged_in.get(url, {"kind": "request", "page": 2}).context["entries"]
    assert [entry.title for entry in page] == ["Contact 0"]


def test_personal_shortcuts(client_logged_in, engineer, machine, other_machine):
    client = client_logged_in
    overview = reverse("core:overview")
    choice = reverse("core:choose_machine")
    assert client.get(choice).status_code == 200
    assert client.get(choice, {"machine": machine.pk}).url == reverse("core:log_entry_create", args=[machine.pk])
    for item in (machine, other_machine, machine):
        client.get(reverse("core:machine_detail", args=[item.pk]))
    save = reverse("core:favorite", args=[machine.pk])
    assert client.get(save).status_code == 405
    assert client.post(save, {"save": 1}).status_code == 302
    context = client.get(overview).context
    assert list(context["favorites"]) == [machine]
    assert context["recent"] == [machine, other_machine]
    client.logout()
    other = User.objects.create_user("other")
    other.groups.add(Group.objects.get(name=ENGINEER))
    client.force_login(other)
    context = client.get(overview).context
    assert not context["favorites"] and not context["recent"]
    client.force_login(engineer)
    client.post(save, {"save": 0})
    assert not engineer.favorite_machines.exists()


def test_quick_entry_uses_current_machine(client_logged_in, machine):
    detail = client_logged_in.get(reverse("core:machine_detail", args=[machine.pk]))
    create = reverse("core:log_entry_create", args=[machine.pk])
    assert f'class="quick-entry" href="{create}"' in detail.content.decode()
    directory = client_logged_in.get(reverse("core:home"))
    choice = reverse("core:choose_machine")
    assert f'class="quick-entry" href="{choice}"' in directory.content.decode()


def test_entry_editor_and_history_links(client_logged_in, engineer, machine):
    client = client_logged_in
    create = reverse("core:log_entry_create", args=[machine.pk]) + "?kind=maintenance"
    issue = create_log_entry(author=engineer, machine=machine, kind=LogKind.ISSUE, title="Stalls")
    invalid = client.post(create, {"resolves": [issue.pk], "text": "Inspected"})
    assert b'href="#id_title"' in invalid.content
    assert b'id="id_text_helptext"' in invalid.content
    assert b'checked' in invalid.content
    assert b'Inspected' in invalid.content

    saved = client.post(create, {
        "event_date": issue.event_date.isoformat(), "source": "remote", "resolves": [issue.pk],
        "title": "Original repair", "text": "Inspected",
    })
    assert saved.url == reverse("core:machine_detail", args=[machine.pk])
    issue.refresh_from_db()
    work = issue.resolved_by
    assert work.title == "Original repair"
    issue_url = reverse("core:log_entry_detail", args=[issue.pk])
    work_url = reverse("core:log_entry_detail", args=[work.pk])
    assert work_url in client.get(issue_url).content.decode()
    amended = client.post(reverse("core:log_entry_amend", args=[work.pk]),
                          {"title": "Fixed", "text": "Details " * 60})
    assert amended.url == work_url
    detail = client.get(work_url).content.decode()
    assert issue_url in detail
    assert "<h1>Fixed</h1>" in detail
    assert "Original repair" in detail
    assert 'class="entry-description"' not in detail
    history = client.get(reverse("core:machine_detail", args=[machine.pk])).content.decode()
    assert 'class="entry-description"' in history
    assert '?kind=maintenance#history' in history
