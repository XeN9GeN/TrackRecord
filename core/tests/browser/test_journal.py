import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def open_entry(page, kind):
    page.locator(".quick-entry").click()
    page.locator(f'a[href="?kind={kind}"]').click()


def save(page, title):
    page.locator("#id_title").fill(title)
    page.locator(".form-actions .primary").click()
    expect(page.locator(".timeline .entry-title").filter(has_text=title)).to_be_visible()


def test_resolve_fault_from_register(machine, workspace):
    page = workspace
    page.goto("/")
    page.locator("#id_q").fill(machine.factory_number)
    page.locator(".filter-submit").click()
    page.locator(".records a").click()
    open_entry(page, "issue")
    save(page, "Pump stopped")
    expect(page.locator(".issues")).to_contain_text("Pump stopped")
    page.locator('.topnav a[href="/issues/"]').click()
    row = page.locator(".activity li").filter(has_text="Pump stopped")
    row.locator('a[href*="kind=maintenance"]').click()
    expect(page.locator('input[name="resolves"]')).to_be_checked()
    save(page, "Pump replaced")
    expect(page.locator(".timeline .badge.resolved")).to_be_visible()
    expect(page.locator(".issues")).to_have_count(0)
    page.locator('.topnav a[href="/issues/"]').click()
    expect(page.locator(".activity")).not_to_contain_text("Pump stopped")


def test_install_update_rollback_remove_and_write_off(machine, equipment, workspace):
    page = workspace
    page.goto("/entries/new/")
    page.locator("#id_machine").fill("duomatik 67")
    page.get_by_role("option", name=str(machine)).click()
    page.locator("form button.primary").click()
    expect(page).to_have_url(f"/machines/{machine.pk}/entries/new/")
    page.goto(f"/machines/{machine.pk}/")
    for kind, title, version in (
        ("equipment_install", "Install", "1.0"),
        ("software_update", "Upgrade", "2.0"),
        ("software_update", "Rollback", "1.0"),
        ("equipment_removal", "Remove", None),
    ):
        open_entry(page, kind)
        page.locator("#id_equipment").fill("controler C-1001")
        page.get_by_role("option", name=str(equipment)).click()
        if version:
            page.locator("#id_software_version").fill(version)
        save(page, title)
        unit_row = page.locator(".records tr").filter(has_text=equipment.serial_number)
        if version:
            expect(unit_row).to_contain_text(version)
        else:
            expect(unit_row).to_have_count(0)
    page.goto(f"/equipment/{equipment.pk}/")
    expect(page.locator(".badge.removed")).to_be_visible()
    expect(page.locator(".facts")).to_contain_text("1.0")
    page.locator('a[href$="/write-off/"]').click()
    save(page, "Retire")
    expect(page.locator(".badge.written_off")).to_be_visible()
    expect(page.locator('a[href$="/write-off/"]')).to_have_count(0)
