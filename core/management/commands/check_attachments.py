from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

from core.attachments import file_digest
from core.models import Attachment


class Command(BaseCommand):
    help = "Check attachment checksums and report missing files and unreferenced storage objects."

    def handle(self, *args, **options):
        expected = set()
        problems = 0
        count = 0
        for attachment in Attachment.objects.iterator():
            count += 1
            key = attachment.storage_key
            expected.add(key)
            try:
                with default_storage.open(key, "rb") as file:
                    if file_digest(file) != attachment.sha256:
                        self.stderr.write(f"Checksum mismatch: {key}")
                        problems += 1
            except FileNotFoundError:
                self.stderr.write(f"Missing original: {key}")
                problems += 1

            if attachment.thumbnail_key:
                expected.add(attachment.thumbnail_key)
                if not default_storage.exists(attachment.thumbnail_key):
                    self.stderr.write(f"Missing thumbnail: {attachment.thumbnail_key}")
                    problems += 1

        for key in sorted(set(_stored_keys("attachments")) - expected):
            self.stderr.write(f"Unreferenced file: {key}")
            problems += 1

        if problems:
            raise CommandError(f"Found {problems} attachment storage problem(s).")
        self.stdout.write(f"Checked {count} attachment(s).")


def _stored_keys(directory):
    try:
        directories, files = default_storage.listdir(directory)
    except FileNotFoundError:
        return
    for name in files:
        yield f"{directory}/{name}"
    for name in directories:
        yield from _stored_keys(f"{directory}/{name}")
