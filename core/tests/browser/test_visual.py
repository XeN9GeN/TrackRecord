"""Small, deterministic visual baselines for the public and authenticated shells."""

import os
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageChops

pytestmark = pytest.mark.browser
BASELINES = Path(__file__).with_name("baselines")


def compare(page, name, request):
    width = page.viewport_size["width"]
    path = BASELINES / f"{name}-{width}.png"
    data = page.screenshot(
        animations="disabled", caret="hide",
        style='body, input, button { font-family: "DejaVu Sans", sans-serif !important; }',
    )
    if os.getenv("UPDATE_VISUALS") == "1" and not os.getenv("CI"):
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        return

    expected = Image.open(path).convert("RGB")
    actual = Image.open(BytesIO(data)).convert("RGB")
    assert actual.size == expected.size
    diff = ImageChops.difference(expected, actual)
    # Ignore subtle rasterization differences. Count a pixel once across channels.
    red, green, blue = diff.split()
    peak = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    changed = sum(peak.histogram()[49:]) / (actual.width * actual.height)
    if changed > 0.01:
        folder = Path("output/browser") / request.node.name
        folder.mkdir(parents=True, exist_ok=True)
        actual.save(folder / "actual.png")
        diff.save(folder / "diff.png")
        pytest.fail(f"{changed:.2%} of pixels changed compared with {path.name}")


@pytest.mark.parametrize("viewport", [(390, 844), (1280, 800)])
def test_login_visual(page, request):
    page.goto("/accounts/login/")
    compare(page, "login", request)


@pytest.mark.parametrize("viewport", [(390, 844), (1280, 800)])
def test_overview_visual(workspace, request):
    workspace.goto("/overview/")
    compare(workspace, "overview", request)
