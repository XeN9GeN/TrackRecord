import re

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from core.models import LogKind
from core.services import create_log_entry


def menus(response):
    assert response.status_code == 200
    return re.findall(r"<nav [^>]+>(.*?)</nav>", response.content.decode(), re.S)


@pytest.mark.parametrize("route", ["overview", "home", "feed", "issues"])
def test_shared_navigation_order_and_current_page(client_logged_in, route):
    main, tabs = menus(client_logged_in.get(reverse("core:" + route)))
    assert re.findall('href="([^"]+)"', main) == [
        reverse("core:" + name)
        for name in ("overview", "feed", "issues", "home", "counterparty_list", "equipment_list")
    ]
    assert re.findall('href="([^"]+)"', tabs) == [
        reverse("core:" + name) for name in ("overview", "home", "feed", "issues")
    ]
    for menu in (main, tabs):
        assert menu.count("aria-current=") == 1
        assert f'href="{reverse("core:" + route)}" aria-current="page"' in menu


def test_entry_detail_highlights_feed_in_both_menus(client_logged_in, machine, engineer):
    entry = create_log_entry(author=engineer, machine=machine, kind=LogKind.REQUEST, title="Service")
    main, tabs = menus(client_logged_in.get(reverse("core:log_entry_detail", args=[entry.pk])))
    for menu in (main, tabs):
        assert menu.count("aria-current=") == 1
        assert f'href="{reverse("core:feed")}" aria-current="location"' in menu


def test_navigation_respects_limited_directory_access(client, engineer):
    engineer.user_permissions.add(Permission.objects.get(codename="view_machine", content_type__app_label="core"))
    client.force_login(engineer)
    response = client.get(reverse("core:home"))
    (main,) = menus(response)
    assert re.findall('href="([^"]+)"', main) == [reverse("core:home")]
    assert b'class="quick-entry"' not in response.content


def test_login_has_no_workspace_navigation(client):
    assert menus(client.get(reverse("login"))) == []
