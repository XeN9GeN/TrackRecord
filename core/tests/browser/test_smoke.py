import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser


def test_workspace_assets(workspace):
    workspace.goto("/overview/")
    expect(workspace.locator(".metrics")).to_have_css("display", "grid")
    expect(workspace.locator(".menu-toggle")).to_have_js_property("hidden", False)
