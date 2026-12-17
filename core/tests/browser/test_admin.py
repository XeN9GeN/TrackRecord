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
    clipped = page.locator(".form-row:visible").evaluate_all(
        "rows => rows.filter(row => row.scrollWidth > row.clientWidth + 1).map(row => row.className)"
    )
    assert not clipped


@pytest.mark.parametrize("viewport", [(320, 640), (390, 844), (768, 1024), (1024, 768), (1366, 768)])
def test_admin_navigation(staff, machine, workspace, viewport):
    page = workspace
    page.goto("/admin/")
    expect(page.locator(".admin-sections section")).to_have_count(4)
    assert_fits(page)
    page.locator('.admin-row a[href="/admin/core/machine/"]').click()
    expect(page.locator("#result_list")).to_contain_text(machine.factory_number)
    assert_fits(page)
    page.locator("#searchbar").fill(machine.factory_number)
    page.locator('#toolbar input[type="submit"]').click()
    if viewport[0] <= 1024:
        page.locator(".admin-filter-toggle").click()
    page.locator('#changelist-filter a[href*="unknown"]').click()
    expect(page.locator("#searchbar")).to_have_value(machine.factory_number)
    page.locator("#result_list tbody th a").click()
    expect(page.locator("#id_factory_number")).to_have_count(0)
    expect(page.locator(".field-factory_number .readonly")).to_have_text(machine.factory_number)
    assert_fits(page)
    page.locator(f'.object-tools a[href="/machines/{machine.pk}/"]').click()
    expect(page.locator("h1")).to_contain_text(machine.factory_number)


@pytest.mark.parametrize("viewport", [(320, 640), (768, 1024), (1024, 768), (1366, 768)])
def test_admin_contact_and_forms(staff, equipment, workspace, viewport):
    page = workspace
    page.goto("/admin/auth/user/add/")
    expect(page.locator(".admin-note")).to_be_visible()
    assert_fits(page)
    for path in ("core/machine/add", f"core/equipment/{equipment.pk}/change"):
        page.goto(f"/admin/{path}/")
        assert_fits(page)
    expect(page.locator("#id_software_version")).to_have_count(0)
    page.goto("/admin/core/counterparty/add/")
    page.locator("#id_name").fill("Test Company")
    page.locator(".add-row a").click()
    page.locator("#id_contacts-0-full_name").fill("Test Contact")
    assert_fits(page)
    page.locator('input[name="_save"]').click()
    page.goto("/admin/core/contactperson/")
    expect(page.locator("#result_list")).to_contain_text("Test Contact")
    assert_fits(page)
