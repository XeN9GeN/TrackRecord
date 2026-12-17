import pytest
from django.utils.translation import gettext
from playwright.sync_api import expect

from core.models import LogKind, MachineStatus
from core.services import create_log_entry

pytestmark = pytest.mark.browser


@pytest.fixture
def repair_machine(engineer, machine, counterparty):
    create_log_entry(author=engineer, machine=machine, kind=LogKind.OWNERSHIP_CHANGE,
                     new_owner=counterparty, title="Delivery")
    create_log_entry(author=engineer, machine=machine, kind=LogKind.STATUS_CHANGE,
                     new_status=MachineStatus.UNDER_REPAIR, title="Repair")
    return machine


def test_search_filter_and_toggle_favorite(repair_machine, other_machine, counterparty, workspace):
    machine = repair_machine
    page = workspace
    page.goto("/")
    rows = page.locator(".records tbody tr")
    expect(rows).to_have_count(2)
    page.locator("#id_q").fill(machine.factory_number)
    page.locator(".filter-submit").click()
    expect(rows).to_have_count(1)
    expect(rows).to_contain_text(machine.factory_number)
    page.locator(".filter-reset").click()
    page.locator("#id_owner").fill("Track")
    page.get_by_role("option", name=counterparty.name).click()
    page.locator("#id_status").select_option("under_repair")
    page.locator(".filter-submit").click()
    expect(page.locator(".filter-chip")).to_have_count(2)
    expect(rows).to_have_count(1)
    href = f"/machines/{machine.pk}/"
    rows.locator(f'a[href="{href}"]').click()
    favorites = page.locator(".shortcuts").filter(
        has=page.get_by_role("heading", name=gettext("Favorite machines"))
    )
    for save in (1, 0):
        page.locator(f'button[name="save"][value="{save}"]').click()
        expect(page.locator(f'button[name="save"][value="{1 - save}"]')).to_be_visible()
        page.locator('.topnav a[href="/overview/"]').click()
        expect(favorites).to_be_visible()
        link = favorites.locator(f'a[href="{href}"]')
        expect(link).to_have_count(save)
        if save:
            link.click()


def test_equipment_and_counterparty_search(equipment, counterparty, workspace):
    for path, query in (("equipment", equipment.serial_number), ("counterparties", counterparty.name)):
        workspace.goto(f"/{path}/")
        workspace.locator("#id_q").fill(query)
        workspace.locator(".filter-submit").click()
        workspace.locator(".records a").filter(has_text=query).click()
        expect(workspace.locator("h1")).to_contain_text(query)
