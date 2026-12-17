"""One real browser per scenario, isolated storage and a PostgreSQL test database per case."""

import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture
def chromium(live_server, transactional_db):
    # Stop Playwright’s event loop before Django tears down the database.
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        yield browser
        browser.close()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    if report.failed:
        item.browser_failed = True


@pytest.fixture
def viewport():
    return 1280, 800


@pytest.fixture
def page(chromium, live_server, settings, request, tmp_path, viewport):
    settings.SESSION_COOKIE_SECURE = settings.CSRF_COOKIE_SECURE = False
    settings.SECURE_SSL_REDIRECT = False
    settings.MEDIA_ROOT = tmp_path
    width, height = viewport
    context = chromium.new_context(
        base_url=live_server.url, locale="ru-RU", timezone_id="Asia/Novosibirsk",
        viewport={"width": width, "height": height}, has_touch=width <= 1024, is_mobile=width <= 1024,
    )
    context.set_default_timeout(5000)
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    tab = context.new_page()
    errors = []
    tab.on("pageerror", lambda error: errors.append(str(error)))
    tab.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    yield tab
    try:
        if getattr(request.node, "browser_failed", False) or errors:
            folder = Path("output/browser") / request.node.name
            folder.mkdir(parents=True, exist_ok=True)
            context.tracing.stop(path=folder / "trace.zip")
            tab.screenshot(path=folder / "failure.png", full_page=True)
        else:
            context.tracing.stop()
        assert not errors, errors
    finally:
        context.close()


@pytest.fixture
def workspace(client_logged_in, settings, live_server, page):
    cookie = settings.SESSION_COOKIE_NAME
    page.context.add_cookies([{
        "name": cookie, "value": client_logged_in.cookies[cookie].value, "url": live_server.url,
    }])
    return page
