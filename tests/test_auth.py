"""Web-level tests for first-run bootstrap, login, lockout, and session revocation."""
import os
import re
import stat

import pytest

from conftest import bootstrap, sign_in
from hop.admin.app import create_app
from hop.config_repository import ConfigRepository, AdminService
from hop.credentials import verify_password
from hop.models import ValidationError

PASSWORD = 'correct horse battery staple'


@pytest.fixture
def config_dir(tmp_path):
    return str(tmp_path / 'config')


@pytest.fixture
def client(config_dir):
    return create_app(config_dir).test_client()


def _form_fields(data):
    return {m.group(1).decode(): m.group(2).decode() for m in
            re.finditer(rb'name="([^"]+)" value="([^"]*)"', data)}


def _csrf(client):
    with client.session_transaction() as session:
        return session.get('csrf')


def test_setup_creates_admin_secret_and_signs_in(client, config_dir):
    page = client.get('/setup')
    assert page.status_code == 200
    bootstrap(client)
    secret = ConfigRepository(config_dir).directory / 'session_secret.key'
    assert secret.is_file()
    if os.name == 'nt':
        # Windows chmod only toggles the read-only bit; the 0o600 mode is a
        # documented no-op there (plan risk list), bounded by the single-user
        # local model. Attribute equivalent: the secret must not be read-only.
        assert not secret.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
    else:
        assert secret.stat().st_mode & 0o777 == 0o600
    assert 'Administrator created. You are signed in.' in client.get('/').text
    # The one-time form is gone afterwards.
    assert client.get('/setup').status_code == 404
    with pytest.raises(ValidationError, match='An active user already exists'):
        AdminService(ConfigRepository(config_dir)).bootstrap_admin('admin', 'Administrator', PASSWORD, 1)


def test_setup_password_mismatch_refused(client):
    data = _form_fields(client.get('/setup').data)
    response = client.post('/setup', data=dict(data, password=PASSWORD, confirm='different'))
    assert response.status_code == 400
    assert 'Passwords do not match.' in response.text
    # No account or secret was created; setup stays available.
    assert client.get('/setup').status_code == 200


def test_login_valid_and_invalid(client):
    bootstrap(client)
    assert client.get('/').status_code == 200
    client.post('/logout', data={'csrf': _csrf(client)})
    assert 'Signed out.' in client.get('/login').text
    response = client.post('/login', data={'csrf': _csrf(client),
                                           'username': 'admin', 'password': 'wrong'})
    assert response.status_code == 400
    assert 'Invalid username or password.' in response.text
    redirect = client.get('/projects')
    assert redirect.status_code == 302
    assert redirect.headers['Location'].endswith('/login')
    sign_in(client)
    assert 'Signed in as admin.' in client.get('/').text
    assert client.get('/projects').status_code == 200


def test_lockout_after_five_failures(client, config_dir):
    bootstrap(client)
    for _ in range(5):
        response = client.post('/login', data={'csrf': _csrf(client),
                                               'username': 'admin', 'password': 'wrong'})
        assert response.status_code == 400
        assert 'Invalid username or password.' in response.text
    # The sixth attempt, even with the correct password, is refused while locked.
    response = client.post('/login', data={'csrf': _csrf(client),
                                           'username': 'admin', 'password': PASSWORD})
    assert response.status_code == 409
    assert 'locked until' in response.text


def test_change_password_revokes_existing_session(client, config_dir):
    bootstrap(client)
    assert client.get('/').status_code == 200
    record = AdminService(ConfigRepository(config_dir))
    state = ConfigRepository(config_dir).read()
    record.change_password(state['users'][0]['id'], PASSWORD, 'new password', state['revision'])
    # The signed-in session's epoch is now stale: the gate must bounce it.
    redirect = client.get('/')
    assert redirect.status_code == 302
    assert redirect.headers['Location'].endswith('/login')
    assert 'This session was revoked; sign in again.' in client.get('/login').text


def test_gate_redirects_to_login_for_protected_routes(client):
    bootstrap(client)
    client.post('/logout', data={'csrf': _csrf(client)})
    for path in ('/', '/projects', '/users', '/templates'):
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers['Location'].endswith('/login')
    # The sign-in page itself stays reachable, and static assets load.
    assert client.get('/login').status_code == 200
    assert client.get('/static/app.css').status_code == 200


def test_pre_bootstrap_redirects_to_setup(client):
    assert client.get('/').status_code == 302
    assert client.get('/').headers['Location'].endswith('/setup')
    assert client.get('/projects').status_code == 302
    assert client.get('/setup').status_code == 200
    login = client.get('/login')
    assert login.status_code == 302
    assert login.headers['Location'].endswith('/setup')


def test_malformed_secret_fails_closed(tmp_path):
    config = tmp_path / 'config'
    config.mkdir()
    (config / 'session_secret.key').write_text('not a secret\n')
    with pytest.raises(ValidationError, match='Session secret file is malformed'):
        create_app(str(config))


def test_user_password_set_and_change_over_web(client, config_dir):
    bootstrap(client)
    service = AdminService(ConfigRepository(config_dir))
    # A shell-only user: no web credentials yet, so the user page must offer "Set".
    user = service.save('users', {'username': 'bianca', 'display_name': 'Bianca',
                                  'email': '', 'system_username': ''},
                        ConfigRepository(config_dir).read()['revision'])
    page = client.get(f"/users/{user['id']}")
    assert f"/users/{user['id']}/password/set" in page.text
    assert '/password/change' not in page.text

    def post(action, **fields):
        with client.session_transaction() as session:
            csrf = session.get('csrf')
        revision = str(ConfigRepository(config_dir).read()['revision'])
        return client.post(f"/users/{user['id']}/password/{action}",
                           data={'csrf': csrf, 'revision': revision, **fields})

    # "Change" is refused for a credential-less account (and vice versa later).
    response = post('change', current='old', password='second', confirm='second')
    assert response.status_code == 400
    assert 'This account has no password; set one instead.' in response.text
    # Mismatched confirmation is refused before anything is stored.
    response = post('set', password='second', confirm='different')
    assert response.status_code == 400
    assert 'Passwords do not match.' in response.text
    # Set succeeds; the new password immediately works at /login.
    response = post('set', password='second', confirm='second')
    assert response.status_code == 302
    client.post('/logout', data={'csrf': _csrf(client)})
    sign_in(client, 'bianca', 'second')
    assert 'Signed in as bianca.' in client.get('/').text
    # Now the page offers "Change", and "Set" is refused.
    page = client.get(f"/users/{user['id']}")
    assert f"/users/{user['id']}/password/change" in page.text
    assert f"/users/{user['id']}/password/set" not in page.text
    response = post('set', password='third', confirm='third')
    assert response.status_code == 400
    assert 'This account already has a password; change it instead.' in response.text
    # Wrong current password is refused; correct current succeeds.
    response = post('change', current='wrong', password='third', confirm='third')
    assert response.status_code == 400
    assert 'Current password is incorrect.' in response.text
    response = post('change', current='second', password='third', confirm='third')
    assert response.status_code == 302
    # The change bumped bianca's epoch: her session is revoked, admin is unaffected.
    assert client.get('/').status_code == 302
    client.post('/logout', data={'csrf': _csrf(client)})
    response = client.post('/login', data={'csrf': _csrf(client), 'username': 'bianca', 'password': 'second'})
    assert response.status_code == 400
    sign_in(client, 'admin', PASSWORD)
    assert 'Signed in as admin.' in client.get('/').text
    client.post('/logout', data={'csrf': _csrf(client)})
    sign_in(client, 'bianca', 'third')
    assert 'Signed in as bianca.' in client.get('/').text


def test_malformed_credentials_fail_closed(client, config_dir):
    """A corrupted v2 credential record must fail closed, never 500."""
    bootstrap(client)
    repo = ConfigRepository(config_dir)
    record = repo.read()['users'][0]
    # Bypass repository validation to simulate a hand-corrupted snapshot.
    text = repo.path.read_text()
    text = text.replace("hash: " + str(record['credentials']['hash']), 'hash: zz')
    repo.path.write_text(text)
    with pytest.raises(ValidationError, match='Credential structure is invalid'):
        verify_password({'salt': 'zz', 'hash': 'bad'}, 'anything')
    # Reading and logging in against the corrupted snapshot both fail closed.
    with pytest.raises(ValidationError, match='Invalid credential structure'):
        repo.read()
    response = client.post('/login', data={'csrf': _csrf(client),
                                           'username': 'admin', 'password': PASSWORD})
    assert response.status_code == 400
    assert 'Invalid credential structure in user record.' in response.text


def test_reset_password_web_admin_only(client, config_dir):
    """An Administrator resets a forgotten password; a User cannot, even on their own account."""
    bootstrap(client)
    repo = ConfigRepository(config_dir)
    service = AdminService(repo)
    bianca = service.save('users', {'username': 'bianca', 'display_name': 'Bianca',
                                    'email': '', 'system_username': ''},
                          repo.read()['revision'])
    service.set_password(bianca['id'], 'old password', repo.read()['revision'])
    page = client.get(f"/users/{bianca['id']}")
    assert f"/users/{bianca['id']}/password/change" in page.text
    assert f"/users/{bianca['id']}/password/reset" in page.text

    def post(action, **fields):
        with client.session_transaction() as session:
            csrf = session.get('csrf')
        return client.post(f"/users/{bianca['id']}/password/{action}",
                           data={'csrf': csrf, 'revision': str(repo.read()['revision']), **fields})

    # Mismatched confirmation is refused before anything is stored.
    response = post('reset', password='fresh', confirm='stale')
    assert response.status_code == 400
    assert 'Passwords do not match.' in response.text
    # Reset succeeds without the current password; the old one is dead.
    response = post('reset', password='fresh', confirm='fresh')
    assert response.status_code == 302
    client.post('/logout', data={'csrf': _csrf(client)})
    response = client.post('/login', data={'csrf': _csrf(client), 'username': 'bianca', 'password': 'old password'})
    assert response.status_code == 400
    sign_in(client, 'bianca', 'fresh')
    assert 'Signed in as bianca.' in client.get('/').text
    # Bianca is a User: her page hides the reset form and the route refuses her.
    page = client.get(f"/users/{bianca['id']}")
    assert '/password/reset' not in page.text
    response = client.post(f"/users/{bianca['id']}/password/reset",
                           data={'csrf': _csrf(client), 'revision': str(repo.read()['revision']),
                                 'password': 'again', 'confirm': 'again'})
    assert response.status_code == 403


def test_reset_password_clears_lockout_and_revokes_sessions(client, config_dir):
    bootstrap(client)
    repo = ConfigRepository(config_dir)
    service = AdminService(repo)
    # Lock the only account out with five failed attempts.
    for _ in range(5):
        response = client.post('/login', data={'csrf': _csrf(client), 'username': 'admin', 'password': 'wrong'})
        assert response.status_code == 400
    # Even the correct password is refused while locked.
    response = client.post('/login', data={'csrf': _csrf(client), 'username': 'admin', 'password': PASSWORD})
    assert response.status_code == 409
    # The signed-in Administrator resets the account; the reset clears the lockout
    # and revokes this session (epoch bump).
    record = repo.read()['users'][0]
    service.reset_password(record['id'], 'brand new', repo.read()['revision'])
    redirect = client.get('/')
    assert redirect.status_code == 302
    assert redirect.headers['Location'].endswith('/login')
    assert 'This session was revoked; sign in again.' in client.get('/login').text
    # Old password no longer works; the new one signs in despite the earlier lockout.
    response = client.post('/login', data={'csrf': _csrf(client), 'username': 'admin', 'password': PASSWORD})
    assert response.status_code == 400
    sign_in(client, 'admin', 'brand new')
    assert 'Signed in as admin.' in client.get('/').text


def test_reset_password_service_preconditions(client, config_dir):
    bootstrap(client)
    repo = ConfigRepository(config_dir)
    service = AdminService(repo)
    # Credential-less account: set, not reset.
    bianca = service.save('users', {'username': 'bianca', 'display_name': 'Bianca',
                                    'email': '', 'system_username': ''},
                          repo.read()['revision'])
    with pytest.raises(ValidationError, match='set one instead'):
        service.reset_password(bianca['id'], 'fresh', repo.read()['revision'])
    # Archived account: read-only.
    service.archive('users', bianca['id'], repo.read()['revision'])
    with pytest.raises(ValidationError, match='Archived records are read-only'):
        service.reset_password(bianca['id'], 'fresh', repo.read()['revision'])
    # Unknown record.
    with pytest.raises(ValidationError, match='does not exist'):
        service.reset_password('u-missing', 'fresh', repo.read()['revision'])
