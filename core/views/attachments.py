from django.conf import settings
from django.contrib.auth.decorators import login_required, permission_required
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from ..attachments import AUDIO_TYPES, PLAYABLE_VIDEO_TYPES
from ..models import Attachment


@login_required
@permission_required("core.view_logentry", raise_exception=True)
@require_safe
@never_cache
def attachment_download(request, pk, *, preview=False):
    attachment = get_object_or_404(Attachment, pk=pk)
    key = attachment.storage_key
    content_type = attachment.content_type
    filename = attachment.original_name
    if preview and attachment.thumbnail_key:
        key = attachment.thumbnail_key
        content_type = "image/jpeg"
        filename = None
    elif preview and content_type not in AUDIO_TYPES and content_type not in PLAYABLE_VIDEO_TYPES:
        raise Http404

    if settings.ATTACHMENT_USE_X_ACCEL_REDIRECT:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = f"/protected-media/{key}"
    else:
        try:
            file = default_storage.open(key, "rb")
        except FileNotFoundError as error:
            raise Http404 from error
        response = FileResponse(file, content_type=content_type)
    response["Content-Disposition"] = content_disposition_header(not preview, filename) or "inline"
    response["X-Content-Type-Options"] = "nosniff"
    return response
