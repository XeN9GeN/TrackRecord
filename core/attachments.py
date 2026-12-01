"""Validate uploaded files and store originals and thumbnails via Django Storage."""

import hashlib
import logging
from contextlib import contextmanager
from io import BytesIO
from pathlib import PurePosixPath
from uuid import uuid4

import magic
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from .models import Attachment

logger = logging.getLogger(__name__)
register_heif_opener(thumbnails=False)

UPLOAD_LIMIT_MB = 24
UPLOAD_LIMIT = UPLOAD_LIMIT_MB * 1024 * 1024
THUMBNAIL_SIZE = (480, 480)
MAX_PHOTO_PIXELS = 40_000_000

PHOTO_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
    "image/heic": "heic",
    "image/heif": "heif",
}
VIDEO_TYPES = {"video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov", "video/x-msvideo": "avi"}
AUDIO_TYPES = {
    "audio/mpeg": "mp3",
    "audio/mp4": "m4a",
    "audio/aac": "aac",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/ogg": "ogg",
    "audio/webm": "webm",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
}
DOCUMENT_TYPES = {
    "application/pdf": "pdf",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/rtf": "rtf",
    "application/msword": "doc",
    "application/vnd.ms-excel": "xls",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
    "application/vnd.oasis.opendocument.presentation": "odp",
}
FILE_TYPES = {
    mime: (kind, extension)
    for kind, types in (
        (Attachment.Kind.PHOTO, PHOTO_TYPES),
        (Attachment.Kind.SCAN, {"image/tiff": "tif"}),
        (Attachment.Kind.VIDEO, VIDEO_TYPES),
        (Attachment.Kind.AUDIO, AUDIO_TYPES),
        (Attachment.Kind.DOCUMENT, DOCUMENT_TYPES),
    )
    for mime, extension in types.items()
}
PLAYABLE_VIDEO_TYPES = {"video/mp4", "video/webm"}


@contextmanager
def attachment_transaction():
    """Roll back storage writes when the database operation fails."""
    stored_keys = []
    try:
        with transaction.atomic():
            yield stored_keys
    except BaseException:
        for key in reversed(stored_keys):
            try:
                default_storage.delete(key)
            except Exception:
                logger.exception("Could not clean up attachment %s", key)
        raise


def file_digest(file):
    return hashlib.file_digest(file, "sha256").hexdigest()


def save_attachments(entry, uploader, uploads, stored_keys):
    if sum(upload.size for upload in uploads) > UPLOAD_LIMIT:
        raise ValidationError(
            _("The combined size of attachments must not exceed %(limit)s MB."),
            params={"limit": UPLOAD_LIMIT_MB},
        )

    for upload in uploads:
        if not upload.size:
            raise ValidationError(_("Attachment “%(name)s” is empty."), params={"name": upload.name})
        upload.seek(0)
        content_type = magic.from_buffer(upload.read(65536), mime=True)
        if content_type not in FILE_TYPES:
            raise ValidationError(
                _("Unsupported file type for “%(name)s”."), params={"name": upload.name},
            )
        kind, extension = FILE_TYPES[content_type]
        upload.seek(0)
        checksum = file_digest(upload)
        upload.seek(0)
        thumbnail = _thumbnail(upload) if kind in (Attachment.Kind.PHOTO, Attachment.Kind.SCAN) else None
        upload.seek(0)

        base_key = f"attachments/{timezone.localdate():%Y/%m}/{uuid4().hex}"
        try:
            storage_key = default_storage.save(f"{base_key}.{extension}", upload, max_length=255)
            stored_keys.append(storage_key)
            thumbnail_key = None
            if thumbnail is not None:
                thumbnail_key = default_storage.save(f"{base_key}-thumb.jpg", thumbnail, max_length=255)
                stored_keys.append(thumbnail_key)
        except OSError as error:
            logger.exception("Could not save an attachment to storage")
            raise ValidationError(
                _("Could not save attachment “%(name)s”."), params={"name": upload.name},
            ) from error
        name = PurePosixPath(upload.name.replace("\\", "/")).name
        name = "".join(character for character in name if character.isprintable()).strip() or f"file.{extension}"
        Attachment.objects.create(
            log_entry=entry,
            original_name=name,
            storage_key=storage_key,
            thumbnail_key=thumbnail_key,
            content_type=content_type,
            size=upload.size,
            sha256=checksum,
            kind=kind,
            uploaded_by=uploader,
        )


def _thumbnail(upload):
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "GIF", "WEBP", "HEIF", "TIFF"]) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise ValueError("Image exceeds the pixel limit")
            image.thumbnail(THUMBNAIL_SIZE)
            preview = ImageOps.exif_transpose(image).convert("RGB")
            output = BytesIO()
            preview.save(output, format="JPEG", quality=85)
            return ContentFile(output.getvalue())
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValidationError(
            _("Could not prepare a preview for “%(name)s”."), params={"name": upload.name},
        ) from error
