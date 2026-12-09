import hashlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO, StringIO
from threading import Barrier

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.urls import reverse
from PIL import Image

from core import attachments
from core.models import Attachment, EquipmentState, LogKind
from core.roles import ENGINEER
from core.services import create_log_entry


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.ATTACHMENT_USE_X_ACCEL_REDIRECT = False


def photo_upload(image_format="PNG"):
    original = BytesIO()
    Image.new("RGB", (800, 400), "blue").save(original, image_format)
    return SimpleUploadedFile(f"photo.{image_format.lower()}", original.getvalue())


def document_upload(name="report.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n%%EOF\n", content_type="image/png")


def entry_data(**fields):
    return {"event_date": "2026-10-01", "source": "site_visit", "title": "Field report", **fields}


@pytest.mark.parametrize("image_format", ["PNG", "HEIF"])
def test_upload_multiple_files_and_show_previews(client_logged_in, engineer, machine, image_format):
    url = reverse("core:log_entry_create", args=[machine.pk]) + "?kind=document"
    get = client_logged_in.get(url)
    assert not get.context["form"].is_bound
    assert b'enctype="multipart/form-data"' in get.content
    assert b'multiple' in get.content

    photo, report = photo_upload(image_format), document_upload()
    response = client_logged_in.post(url, entry_data(attachments=[photo, report]))
    assert response.status_code == 302
    entry = machine.log_entries.get()
    picture, document = entry.attachments.all()
    assert picture.kind == Attachment.Kind.PHOTO
    assert document.kind == Attachment.Kind.DOCUMENT
    assert document.uploaded_by == engineer
    assert document.content_type == "application/pdf"
    assert document.sha256 == hashlib.sha256(report.file.getvalue()).hexdigest()
    assert document.storage_key.endswith(".pdf")
    assert not document.thumbnail_key

    preview = reverse("core:attachment_preview", args=[picture.pk])
    download = reverse("core:attachment_download", args=[document.pk])
    for page in (response.url, reverse("core:log_entry_detail", args=[entry.pk])):
        content = client_logged_in.get(page).content.decode()
        assert preview in content
        assert download in content
    thumbnail = client_logged_in.get(preview)
    assert thumbnail["Content-Type"] == "image/jpeg"
    with Image.open(BytesIO(b"".join(thumbnail.streaming_content))) as image:
        assert image.size == (480, 240)

    response = client_logged_in.get(download)
    assert response["Content-Disposition"] == 'attachment; filename="report.pdf"'
    assert response["X-Content-Type-Options"] == "nosniff"
    assert b"".join(response.streaming_content) == report.file.getvalue()
    assert client_logged_in.get(reverse("core:attachment_preview", args=[document.pk])).status_code == 404


def test_download_requires_login_and_uses_internal_redirect(client, engineer, machine, settings):
    settings.ATTACHMENT_USE_X_ACCEL_REDIRECT = True
    entry = create_log_entry(
        machine=machine, author=engineer, title="Report", kind=LogKind.DOCUMENT,
        attachments=[document_upload("акт.pdf")],
    )
    document = entry.attachments.get()
    url = reverse("core:attachment_download", args=[document.pk])
    response = client.get(url)
    assert response.status_code == 302
    assert "X-Accel-Redirect" not in response
    client.force_login(engineer)
    assert client.get(url).status_code == 403
    preview = reverse("core:attachment_preview", args=[document.pk])
    assert client.get(preview).status_code == 403
    engineer.groups.add(Group.objects.get(name=ENGINEER))
    response = client.get(url)
    assert response["X-Accel-Redirect"] == f"/protected-media/{document.storage_key}"
    assert response["Content-Disposition"].startswith("attachment; filename*=utf-8''")
    assert "private" in response["Cache-Control"]
    assert client.get(response["X-Accel-Redirect"]).status_code == 404


def test_add_attachments_without_creating_text_revision(client_logged_in, engineer, machine):
    entry = create_log_entry(
        machine=machine, author=engineer, title="Report", kind=LogKind.DOCUMENT,
        attachments=[document_upload()],
    )
    url = reverse("core:log_entry_amend", args=[entry.pk])
    response = client_logged_in.post(url, {
        "title": entry.title, "text": entry.text, "attachments": [document_upload("second.pdf")],
    })
    assert response.status_code == 302
    entry.refresh_from_db()
    assert entry.edited_at is not None
    assert list(entry.attachments.values_list("original_name", flat=True)) == ["report.pdf", "second.pdf"]
    assert not entry.revisions.exists()


@pytest.mark.django_db(transaction=True)
def test_concurrent_uploads_share_one_quota(engineer, machine, other_machine, settings):
    settings.ATTACHMENT_USER_QUOTA_MIB = 1
    start = Barrier(2, timeout=5)

    def submit(target):
        upload = SimpleUploadedFile("report.pdf", b"%PDF-1.4\n" + b" " * (600 * 1024) + b"%%EOF\n")
        try:
            start.wait()
            return create_log_entry(
                machine=target, author=engineer, title="Report", kind=LogKind.DOCUMENT, attachments=[upload],
            )
        except ValidationError as error:
            return error
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [machine, other_machine]))
    assert sum(isinstance(result, ValidationError) for result in results) == 1
    assert Attachment.objects.filter(uploaded_by=engineer).count() == 1


def test_write_off_accepts_attachments(client_logged_in, equipment):
    response = client_logged_in.post(
        reverse("core:equipment_write_off", args=[equipment.pk]), entry_data(attachments=[document_upload()]),
    )
    assert response.status_code == 302
    entry = equipment.log_entries.get()
    assert entry.machine is None
    assert entry.attachments.get().original_name == "report.pdf"


@pytest.mark.parametrize("failure", ["type", "size", "storage"])
def test_failed_upload_rolls_back_entry_state_and_files(
    client_logged_in, machine, equipment, tmp_path, monkeypatch, failure,
):
    uploads = [photo_upload(), document_upload()]
    if failure == "type":
        uploads[1] = SimpleUploadedFile("page.png", b"<html><body>HTML</body></html>", content_type="image/png")
    elif failure == "size":
        monkeypatch.setattr(attachments, "UPLOAD_LIMIT", sum(upload.size for upload in uploads) - 1)
    else:
        original_save = default_storage.save

        def failing_save(name, *args, **kwargs):
            if name.endswith(".pdf"):
                raise OSError("Storage failure")
            return original_save(name, *args, **kwargs)

        monkeypatch.setattr(default_storage, "save", failing_save)

    url = reverse("core:log_entry_create", args=[machine.pk]) + "?kind=equipment_install"
    response = client_logged_in.post(url, entry_data(equipment=equipment.pk, attachments=uploads))
    assert response.status_code == 200
    assert response.context["form"].non_field_errors()
    assert not machine.log_entries.exists()
    assert not Attachment.objects.exists()
    equipment.refresh_from_db()
    assert equipment.state == EquipmentState.IN_STOCK
    assert equipment.current_machine is None
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_check_attachments_reports_corruption_and_orphans(engineer, machine):
    entry = create_log_entry(
        machine=machine, author=engineer, title="Report", kind=LogKind.DOCUMENT, attachments=[document_upload()],
    )
    output = StringIO()
    call_command("check_attachments", stdout=output)
    assert "Checked 1 attachment(s)." in output.getvalue()

    original = entry.attachments.get().storage_key
    default_storage.delete(original)
    default_storage.save(original, ContentFile(b"changed"))
    orphan = default_storage.save("attachments/unreferenced.pdf", ContentFile(b"orphan"))

    errors = StringIO()
    with pytest.raises(CommandError, match="Found 2"):
        call_command("check_attachments", stderr=errors)
    assert f"Checksum mismatch: {original}" in errors.getvalue()
    assert f"Unreferenced file: {orphan}" in errors.getvalue()
