import pytest
from django.contrib.auth.models import Group
from playwright.sync_api import expect

from core.roles import ADMINISTRATOR

pytestmark = pytest.mark.browser


@pytest.fixture
def staff(engineer):
    engineer.is_staff = True
    engineer.save()
    engineer.groups.add(Group.objects.get(name=ADMINISTRATOR))


def assert_fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


@pytest.mark.parametrize("viewport", [(320, 640), (390, 844), (768, 1024), (1366, 768)])
def test_admin_navigation(staff, machine, workspace, viewport):
    page = workspace
    page.goto("/admin/")
    expect(page.locator(".admin-sections section")).to_have_count(4)
    assert_fits(page)
    page.locator('.admin-row a[href="/admin/core/machine/"]').click()
    expect(page.locator("#result_list")).to_contain_text(machine.factory_number)
    assert_fits(page)
