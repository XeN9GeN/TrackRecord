import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def test_login_logout_and_protected_redirect(client_logged_in, engineer, page):
    # The Django client grants group membership, the browser starts anonymous.
    page.goto("/overview/")
    expect(page).to_have_url(re.compile(r"/accounts/login/\?next=/overview/$"))
    for password in ("wrong", "secret-pass-1"):
        page.locator("#id_username").fill(engineer.username)
        page.locator("#id_password").fill(password)
        page.locator("form .primary").click()
        if password == "wrong":
            expect(page.locator(".errors")).to_be_visible()
    expect(page.locator(".metrics")).to_be_visible()
    page.locator(".account button").click()
    expect(page.locator("#id_password")).to_be_visible()
    page.goto("/")
    expect(page.locator("#id_password")).to_be_visible()


@pytest.mark.parametrize("viewport", [
    (320, 640), (390, 844), (430, 932), (768, 1024), (1024, 768), (1366, 768), (1920, 1080),
])
def test_responsive_workspace(machine, viewport, workspace):
    page = workspace
    width, _ = viewport
    page.goto("/overview/")
    check_width(page)
    nav = page.locator(".topnav")
    toggle = page.locator(".menu-toggle")
    tabs = page.locator(".mobile-tabs")
    if width < 1180:
        expect(nav).to_be_hidden()
        toggle.click()
        expect(nav).to_be_visible()
        page.keyboard.press("Escape")
        expect(toggle).to_be_focused()
        expect(nav).to_be_hidden()
    else:
        expect(nav).to_be_visible()
        expect(toggle).to_be_hidden()
    if width <= 760:
        expect(tabs).to_be_visible()
        tabs.locator('a[href="/"]').tap()
    else:
        expect(tabs).to_be_hidden()
        if width < 1180:
            toggle.click()
        nav.locator('a[href="/"]').click()
    expect(page.locator(".records")).to_be_visible()
    assert page.locator(".filter-settings").evaluate("panel => panel.open") == (width > 860)
    check_width(page)
    page.locator(f'.records a[href="/machines/{machine.pk}/"]').click()
    check_width(page)
    page.locator(".quick-entry").click()
    page.locator('a[href="?kind=maintenance"]').click()
    page.locator("#id_title").fill("Inspection")
    expect(tabs).to_be_hidden()
    page.locator("#id_title").blur()
    check_width(page)
    # Trial click checks actual hit testing, including fixed overlays.
    page.locator(".form-actions .primary").click(trial=True)


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator(".table-scroll, .card, main").evaluate_all(
        "items => items.every(item => item.scrollWidth <= item.clientWidth + 1)"
    )
