import json
import os
from pathlib import Path
import re
import subprocess
import sys


def test_production_asset_releases(tmp_path):
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="config.settings", DEBUG="False", STATIC_ROOT=str(tmp_path))

    def collect():
        subprocess.run(
            [sys.executable, "manage.py", "collectstatic", "--noinput", "--verbosity=0"],
            cwd=root, env=env, check=True,
        )
        return json.loads((tmp_path / "staticfiles.json").read_text())["paths"]

    paths = collect()
    for name in ("css/tokens.css", "css/admin.css", "js/admin-list.js", "js/navigation.js", "js/searchable-select.js", "admin/css/base.css"):
        assert re.search(r"\.[0-9a-f]{12}\.", paths[name])
        assert (tmp_path / paths[name]).is_file()

    # Deployments must retain files that are still referenced by older pages.
    previous = tmp_path / "css/base.0123456789ab.css"
    previous.write_text("body {}")
    assert collect() == paths
    assert previous.is_file()
