"""Shared helpers for web-level tests: first-run bootstrap and sign-in."""
import re

CSRF_RE = re.compile(rb'name="csrf" value="([^"]+)"')
REVISION_RE = re.compile(rb'name="revision" value="([^"]+)"')


def _csrf(data):
    match = CSRF_RE.search(data)
    assert match, 'csrf token not found in page'
    return match.group(1).decode()


def bootstrap(client, username='admin', display_name='Administrator',
              password='correct horse battery staple', confirm=None):
    """Complete the one-time /setup form and return the redirect response."""
    data = client.get('/setup').data
    response = client.post('/setup', data=dict(
        csrf=_csrf(data), revision=REVISION_RE.search(data).group(1).decode(),
        username=username, display_name=display_name, password=password,
        confirm=confirm if confirm is not None else password))
    assert response.status_code == 302, response.data
    return response


def sign_in(client, username='admin', password='correct horse battery staple'):
    """Submit the /login form and return the redirect response."""
    data = client.get('/login').data
    response = client.post('/login', data=dict(csrf=_csrf(data), username=username, password=password))
    assert response.status_code == 302, response.data
    return response
