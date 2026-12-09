import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from core.client_ip import get_client_ip


def test_forwarded_client_ip_requires_explicit_proxy_mode(rf, settings):
    request = rf.get("/", REMOTE_ADDR="127.0.0.1", HTTP_X_TRACKRECORD_CLIENT_IP="2001:0db8::1")
    settings.TRUST_PROXY_HEADERS = False
    assert get_client_ip(request) == "127.0.0.1"
    settings.TRUST_PROXY_HEADERS = True
    assert get_client_ip(request) == "2001:db8::1"
    request.META["HTTP_X_TRACKRECORD_CLIENT_IP"] = "invalid"
    assert get_client_ip(request) == "127.0.0.1"


@pytest.mark.django_db
def test_login_lockout_is_scoped_to_client_ip_and_username(client, settings):
    settings.TRUST_PROXY_HEADERS = True
    settings.AXES_FAILURE_LIMIT = 1
    first = User.objects.create_user("first", password="valid-first-password")
    second = User.objects.create_user("second", password="valid-second-password")
    url = reverse("login")
    headers = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_TRACKRECORD_CLIENT_IP": "192.0.2.1"}

    client.post(url, {"username": first.username, "password": "incorrect"}, **headers)
    first_login = {"username": first.username, "password": "valid-first-password"}
    assert client.post(url, first_login, **headers).status_code == 429
    other_ip = {**headers, "HTTP_X_TRACKRECORD_CLIENT_IP": "192.0.2.2"}
    assert client.post(url, first_login, **other_ip).status_code == 302
    client.logout()
    assert client.post(url, {"username": second.username, "password": "valid-second-password"}, **headers).status_code == 302
