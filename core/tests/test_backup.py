import subprocess
from uuid import uuid4

import pytest
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from core.management.commands.backup import postgres_env
from core.models import LogKind
from core.services import create_log_entry
from core.tests.test_attachments import photo_upload


@pytest.mark.django_db(transaction=True)
def test_restore_snapshot(engineer, machine, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "live"
    root = tmp_path / "copies"
    entry = create_log_entry(author=engineer, machine=machine, kind=LogKind.DOCUMENT,
                             title="Backup test", attachments=[photo_upload()])
    item = entry.attachments.get()
    call_command("backup", root)
    call_command("backup", root)
    first, second = sorted(root.iterdir())
    assert (second / "timezone.txt").read_text().strip() == settings.TIME_ZONE
    assert (first / "media" / item.storage_key).samefile(second / "media" / item.storage_key)
    with default_storage.open(item.thumbnail_key) as preview:
        assert (second / "media" / item.thumbnail_key).read_bytes() == preview.read()

    database = "test_restore_" + uuid4().hex
    with connection.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE "{database}"')
        try:
            env = dict(postgres_env(), PGDATABASE=database)
            subprocess.run(["pg_restore", "--exit-on-error", "-d", database, second / "database.dump"],
                           check=True, env=env)
            restored = subprocess.check_output(["psql", "-XAtc", "SELECT storage_key FROM core_attachment"],
                                               env=env, text=True)
            assert restored.strip() == item.storage_key
        finally:
            cursor.execute(f'DROP DATABASE "{database}"')
    new_entry = create_log_entry(author=engineer, machine=machine, kind=LogKind.DOCUMENT,
                                 title="Missing file", attachments=[photo_upload()])
    default_storage.delete(new_entry.attachments.get().storage_key)
    with pytest.raises(CommandError):
        call_command("backup", root)
    assert sorted(root.iterdir()) == [first, second]
