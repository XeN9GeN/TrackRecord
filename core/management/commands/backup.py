"""Export a consistent PostgreSQL snapshot and its immutable attachments."""

import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from core.attachments import file_digest
from core.models import Attachment


def postgres_env():
    info = connection.connection.info
    return dict(os.environ, PGHOST=info.host, PGPORT=str(info.port), PGDATABASE=info.dbname,
                PGUSER=info.user, PGPASSWORD=info.password or "")


def snapshot(dump):
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        cursor.execute("SELECT pg_export_snapshot()")
        snapshot_id = cursor.fetchone()[0]
        subprocess.run(["pg_dump", "--no-password", "--format=custom", "--snapshot", snapshot_id,
                        "--file", dump], env=postgres_env(), check=True)
        return list(Attachment.objects.values_list("storage_key", "sha256", "thumbnail_key"))


def copy_item(key, media, previous, checksum=None):
    if not key.startswith("attachments/") or ".." in Path(key).parts:
        raise CommandError(f"Invalid storage key: {key}")
    target = media / key
    target.parent.mkdir(parents=True, exist_ok=True)
    if previous and (previous / key).is_file():
        os.link(previous / key, target)
    else:
        with default_storage.open(key, "rb") as source, target.open("xb") as dest:
            shutil.copyfileobj(source, dest)
    if checksum:
        with target.open("rb") as file:
            if file_digest(file) != checksum:
                raise CommandError(f"Checksum mismatch: {key}")


class Command(BaseCommand):
    help = "Create a timestamped backup in a private directory on a separate disk."

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)

    def handle(self, *args, **options):
        root = options["directory"].resolve()
        if any(root.is_relative_to(Path(path).resolve()) for path in (settings.MEDIA_ROOT, settings.STATIC_ROOT)):
            raise CommandError("Choose a destination outside media and static files.")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        previous = max(root.glob("trackrecord-*/media"), default=None)
        name = datetime.now(timezone.utc).strftime("trackrecord-%Y%m%dT%H%M%S%fZ")
        try:
            with TemporaryDirectory(dir=root) as work:
                stage = Path(work)
                (stage / "timezone.txt").write_text(settings.TIME_ZONE + "\n", encoding="utf-8")
                media = stage / "media"
                media.mkdir()
                files = snapshot(stage / "database.dump")
                for key, checksum, preview in files:
                    copy_item(key, media, previous, checksum)
                    if preview:
                        copy_item(preview, media, previous)
                stage.rename(root / name)
        except (OSError, subprocess.CalledProcessError) as error:
            raise CommandError(f"Backup failed: {error}") from error
        self.stdout.write(f"Saved {name} with {len(files)} attachments.")
