from ipaddress import ip_address

from django.conf import settings


def get_client_ip(request):
    """Read the client address set by the trusted edge when proxy mode is enabled."""
    if settings.TRUST_PROXY_HEADERS:
        address = request.META.get("HTTP_X_TRACKRECORD_CLIENT_IP", "")
        try:
            return str(ip_address(address))
        except ValueError:
            pass
    return request.META.get("REMOTE_ADDR")
