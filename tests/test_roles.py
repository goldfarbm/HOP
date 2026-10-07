"""Roles milestone: per-project membership, role guards (web + shell), and schema v3.

Covers planning/roles_plan.md test areas 1-7:
  1. v3 introduced only by the first `User`-role or membership write.
  2. `user_data` default role `User`; invalid roles rejected; bootstrap stays Administrator.
  3. `set_project_members` validation, conflict, history, and clear semantics.
  4. `authorize_project` matrix plus session revocation and archival.
  5. Web guards: Artist read-only; Supervisor/Lead manage members; User is scoped.
  6. Shell gating in `resolve()`: members hop, non-members get `no_access`.
  7. Non-admins cannot create users, archive, or edit project settings.
"""
import pytest
from hop.admin.app import create_app
from conftest import bootstrap, sign_in
from hop.config_repository import ConfigRepository, AdminService
from hop.credentials import AuthorizationError
from hop.layouts import starter
from hop.models import ValidationError, ConflictError, user_data, member_list
from hop.resolution import Resolver, ResolveRequest, CallerContext, ResolutionError

PASSWORD = 'correct horse battery staple'


def user_payload(username, system_username=''):
    return dict(username=username, display_name=username.capitalize(), email='', system_username=system_username)


def csrf(client):
    with client.session_transaction() as session:
        return session['csrf']


@pytest.fixture
def repo(tmp_path):
    return ConfigRepository(tmp_path / 'config')


@pytest.fixture
def cast(repo, tmp_path):
    """Administrator, two projects, four users; supervisor/lead/artist are demo members."""
    service = AdminService(repo)
    admin = service.bootstrap_admin('admin', 'Administrator', PASSWORD, 0)
    demo = service.save('projects', dict(name='Demo', code='demo', type='film',
                                         root=str(tmp_path / 'demo_root'), layout=starter('film')), 1)
    other = service.save('projects', dict(name='Other', code='other', type='film',
                                          root=str(tmp_path / 'other_root'), layout=starter('film')), 2)
    supervisor = service.save('users', user_payload('supervisor'), 3)
    lead = service.save('users', user_payload('lead'), 4)
    artist = service.save('users', user_payload('artist'), 5)
    plain = service.save('users', user_payload('plain'), 6)
    service.set_project_members(demo['id'], [
        {'user': supervisor['id'], 'role': 'supervisor'},
        {'user': lead['id'], 'role': 'lead'},
        {'user': artist['id'], 'role': 'artist'}], 7)
    return dict(repo=repo, service=service, admin=admin, demo=demo, other=other,
                supervisor=supervisor, lead=lead, artist=artist, plain=plain)


@pytest.fixture
def web(tmp_path):
    """Bootstrapped web app: one project, supervisor/lead/artist members, one non-member."""
    repository = ConfigRepository(tmp_path / 'config')
    bootstrap(create_app(repository.directory).test_client())
    service = AdminService(repository)
    project = service.save('projects', dict(name='Demo', code='demo', type='film',
                                            root=str(tmp_path / 'production'), layout=starter('film')), 1)
    users = {}
    for index, username in enumerate(('supervisor', 'lead', 'artist', 'plain'), start=2):
        users[username] = service.save('users', user_payload(username), index)
    service.set_project_members(project['id'], [
        {'user': users['supervisor']['id'], 'role': 'supervisor'},
        {'user': users['lead']['id'], 'role': 'lead'},
        {'user': users['artist']['id'], 'role': 'artist'}], 6)
    for user in users.values():
        service.set_password(user['id'], PASSWORD, repository.read()['revision'])
    return dict(repo=repository, project=project, users=users)


def client_for(web, username):
    client = create_app(web['repo'].directory).test_client()
    sign_in(client, username=username)
    return client


@pytest.fixture
def shell(tmp_path):
    """Service-level scene with both project roots on disk; leaver is archived after membership."""
    repository = ConfigRepository(tmp_path / 'config')
    service = AdminService(repository)
    service.bootstrap_admin('admin', 'Administrator', PASSWORD, 0)
    demo = service.save('projects', dict(name='Demo', code='demo', type='film',
                                         root=str(tmp_path / 'demo_root'), layout=starter('film')), 1)
    other = service.save('projects', dict(name='Other', code='other', type='film',
                                          root=str(tmp_path / 'other_root'), layout=starter('film')), 2)
    supervisor = service.save('users', user_payload('supervisor'), 3)
    lead = service.save('users', user_payload('lead'), 4)
    artist = service.save('users', dict(user_payload('artist'), system_username='artist-os'), 5)
    plain = service.save('users', dict(user_payload('plain'), system_username='plain-os'), 6)
    leaver = service.save('users', user_payload('leaver'), 7)
    service.set_project_members(demo['id'], [
        {'user': supervisor['id'], 'role': 'supervisor'},
        {'user': lead['id'], 'role': 'lead'},
        {'user': artist['id'], 'role': 'artist'},
        {'user': leaver['id'], 'role': 'artist'}], 8)
    for root in ('demo_root', 'other_root'):
        (tmp_path / root).mkdir()
    service.archive('users', leaver['id'], 9)
    return dict(demo=demo, other=other, supervisor=supervisor, lead=lead, artist=artist,
                plain=plain, leaver=leaver, resolver=Resolver(repository))


# --- area 1: schema versioning ------------------------------------------------

def test_schema_v3_introduced_only_by_first_user_role_or_membership(repo, tmp_path):
    service = AdminService(repo)
    service.bootstrap_admin('admin', 'Administrator', PASSWORD, 0)
    assert repo.read()['schema_version'] == 2  # credentials only
    ops = service.save('users', dict(user_payload('ops'), role='Administrator'), 1)
    project = service.save('projects', dict(name='Ops', code='ops', type='film',
                                            root=str(tmp_path / 'ops_root'), layout=starter('film')), 2)
    assert repo.read()['schema_version'] == 2  # Administrator-only accounts and empty memberships stay v2
    service.set_project_members(project['id'], [{'user': ops['id'], 'role': 'supervisor'}], 3)
    assert repo.read()['schema_version'] == 3  # first membership write introduces v3
    service.set_project_members(project['id'], [], 4)
    assert repo.read()['schema_version'] == 3  # the version never decreases


# --- area 2: user roles -------------------------------------------------------

def test_user_role_defaults_and_validation(repo):
    service = AdminService(repo)
    assert user_data(user_payload('plain'))['role'] == 'User'  # new users default to User
    assert user_data(dict(user_payload('root'), role='Administrator'))['role'] == 'Administrator'
    with pytest.raises(ValidationError, match='Role must be Administrator or User.'):
        user_data(dict(user_payload('x'), role='supervisor'))
    with pytest.raises(ValidationError, match='Role must be Administrator or User.'):
        service.save('users', dict(user_payload('x'), role='supervisor'), 0)
    assert service.bootstrap_admin('admin', 'Administrator', PASSWORD, 0)['role'] == 'Administrator'


# --- area 3: project membership -----------------------------------------------

def test_member_list_rules():
    assert member_list([{'user': 'a', 'role': 'supervisor'}, {'user': 'b', 'role': 'lead'}]) == [
        {'user': 'a', 'role': 'supervisor'}, {'user': 'b', 'role': 'lead'}]
    with pytest.raises(ValidationError, match='Project role must be supervisor, lead, or artist.'):
        member_list([{'user': 'a', 'role': 'producer'}])
    with pytest.raises(ValidationError, match='at most once per project.'):
        member_list([{'user': 'a', 'role': 'lead'}, {'user': 'a', 'role': 'artist'}])
    with pytest.raises(ValidationError, match='user and a role.'):
        member_list([{'user': 'a'}])


def test_set_project_members_rejects_invalid_references(cast):
    service, repo, demo, plain = cast['service'], cast['repo'], cast['demo'], cast['plain']
    with pytest.raises(ValidationError, match='Record does not exist.'):
        service.set_project_members('missing', [{'user': plain['id'], 'role': 'artist'}], repo.read()['revision'])
    service.archive('users', plain['id'], repo.read()['revision'])
    with pytest.raises(ValidationError, match='Members must be active users.'):
        service.set_project_members(demo['id'], [{'user': plain['id'], 'role': 'artist'}], repo.read()['revision'])
    service.archive('projects', demo['id'], repo.read()['revision'])
    with pytest.raises(ValidationError, match='Archived projects are read-only.'):
        service.set_project_members(demo['id'], [{'user': cast['supervisor']['id'], 'role': 'lead'}], repo.read()['revision'])


def test_set_project_members_conflict_history_and_clear(cast):
    service, repo, demo = cast['service'], cast['repo'], cast['demo']
    plain_id = cast['plain']['id']
    with pytest.raises(ConflictError):
        service.set_project_members(demo['id'], [{'user': plain_id, 'role': 'artist'}], 1)  # stale revision
    expected = repo.read()['revision']
    updated = service.set_project_members(demo['id'], [{'user': plain_id, 'role': 'artist'}], expected)
    assert {'user': plain_id, 'role': 'artist'} in updated['members']
    assert (repo.directory / 'history' / ('revision-%06d.yaml' % expected)).is_file()
    assert service.set_project_members(demo['id'], [], repo.read()['revision'])['members'] == []


# --- area 4: authorize_project ------------------------------------------------

def test_authorize_project_matrix(cast):
    service = cast['service']
    admin, demo, other = cast['admin'], cast['demo'], cast['other']
    supervisor, plain = cast['supervisor'], cast['plain']
    assert service.authorize_project(admin['id'], 1, demo['id'])['id'] == admin['id']  # admin passes any project
    assert service.authorize_project(admin['id'], 1, other['id'])['id'] == admin['id']
    assert service.authorize_project(supervisor['id'], 0, demo['id'])['id'] == supervisor['id']  # member passes
    with pytest.raises(AuthorizationError, match='do not have access to this project.'):
        service.authorize_project(plain['id'], 0, demo['id'])  # non-member denied
    with pytest.raises(AuthorizationError, match='do not have access to this project.'):
        service.authorize_project(supervisor['id'], 0, other['id'])  # membership is per project


def test_authorize_project_revocation_and_archival(cast):
    service, repo = cast['service'], cast['repo']
    demo, supervisor, admin = cast['demo'], cast['supervisor'], cast['admin']
    service.set_password(supervisor['id'], PASSWORD, repo.read()['revision'])
    with pytest.raises(AuthorizationError, match='revoked'):  # epoch bump invalidates the old session
        service.authorize_project(supervisor['id'], 0, demo['id'])
    assert service.authorize_project(supervisor['id'], 1, demo['id'])['id'] == supervisor['id']
    service.archive('users', supervisor['id'], repo.read()['revision'])
    with pytest.raises(AuthorizationError, match='no longer valid'):
        service.authorize_project(supervisor['id'], 1, demo['id'])
    service.archive('projects', demo['id'], repo.read()['revision'])
    with pytest.raises(AuthorizationError, match='do not have access to this project.'):
        service.authorize_project(cast['lead']['id'], 0, demo['id'])  # archived project: members denied
    assert service.authorize_project(admin['id'], 1, demo['id'])['id'] == admin['id']  # admin keeps read-only access; routes block edits


# --- area 5: web guards -------------------------------------------------------

def test_artist_views_and_previews_but_cannot_manage(web):
    url = '/projects/' + web['project']['id']
    artist = client_for(web, 'artist')
    assert artist.get(url).status_code == 200  # read access to their own project
    assert artist.get(url + '/members').status_code == 403
    assert artist.post(url, data=dict(csrf=csrf(artist))).status_code == 403  # settings stay admin-only
    directories = url + '/directories'
    assert artist.get(directories).status_code == 200
    preview = artist.post(directories, data=dict(csrf=csrf(artist), kind='project', action='preview'))
    assert preview.status_code == 200
    assert b'Creation preview' in preview.data  # artists can preview a plan
    assert b'plan_token' not in preview.data  # ...but the apply form stays hidden from them
    assert artist.post(directories, data=dict(csrf=csrf(artist), action='apply')).status_code == 403


def test_supervisor_and_lead_assign_members(web):
    url = '/projects/' + web['project']['id'] + '/members'
    users, repo = web['users'], web['repo']

    def assign(client, **roles):
        data = dict(csrf=csrf(client), revision=str(repo.read()['revision']))
        data.update(('role_' + users[name]['id'], role) for name, role in roles.items())
        assert client.post(url, data=data).status_code == 302
        return repo.read()['projects'][0]['members']

    supervisor = client_for(web, 'supervisor')
    page = supervisor.get(url)
    assert page.status_code == 200 and b'Project members' in page.data
    members = assign(supervisor, supervisor='supervisor', lead='lead', artist='artist', plain='artist')
    assert {'user': users['plain']['id'], 'role': 'artist'} in members  # supervisor adds a non-member

    lead = client_for(web, 'lead')
    assert lead.get(url).status_code == 200
    members = assign(lead, supervisor='supervisor', lead='lead', artist='lead', plain='artist')
    assert {'user': users['artist']['id'], 'role': 'lead'} in members  # lead changes an existing role


def test_plain_user_home_and_listings_are_scoped(web):
    plain = client_for(web, 'plain')
    home = plain.get('/')
    assert home.status_code == 200
    assert 'Your active projects' in home.text  # scoped overview card
    assert 'Active users' not in home.text
    assert 'Create project' not in home.text
    assert b'href="/users"' not in home.data  # no Users nav
    projects = plain.get('/projects')
    assert projects.status_code == 200 and 'Demo' not in projects.text  # projects they do not belong to
    archived = plain.get('/projects?status=archived')
    assert archived.status_code == 200 and 'Demo' not in archived.text
    assert plain.get('/users').status_code == 403
    assert plain.get('/projects/' + web['project']['id']).status_code == 403


# --- area 7: non-admin write access --------------------------------------------

def test_non_admins_cannot_create_users_archive_or_edit_settings(web):
    url = '/projects/' + web['project']['id']
    for username in ('plain', 'artist'):  # non-member and member alike stay read-only
        client = client_for(web, username)
        data = dict(csrf=csrf(client), revision=str(web['repo'].read()['revision']))
        new_user = dict(data, username='intruder', display_name='Intruder',
                        email='', system_username='', role='User')
        assert client.post('/users/new', data=new_user).status_code == 403
        assert client.post(url + '/archive', data=data).status_code == 403
        assert client.post(url, data=data).status_code == 403


# --- area 6: shell gating ------------------------------------------------------

def test_admin_and_members_resolve_their_project(shell):
    resolver, demo = shell['resolver'], shell['demo']
    for username in ('admin', 'supervisor', 'lead'):
        plan = resolver.resolve(ResolveRequest('demo'), CallerContext(username=username))
        assert plan.context['username'] == username
        assert plan.context['destination'] == demo['root']
    plan = resolver.resolve(ResolveRequest('demo'), CallerContext(system_username='artist-os'))
    assert plan.context['username'] == shell['artist']['username']  # OS identity resolves to the member


def test_non_member_denied_on_both_caller_paths(shell):
    resolver = shell['resolver']
    for caller in (CallerContext(username='plain'), CallerContext(system_username='plain-os')):
        with pytest.raises(ResolutionError) as error:
            resolver.resolve(ResolveRequest('demo'), caller)
        assert error.value.code == 'no_access'


def test_member_of_other_project_denied(shell):
    with pytest.raises(ResolutionError) as error:
        shell['resolver'].resolve(ResolveRequest('other'), CallerContext(username='supervisor'))
    assert error.value.code == 'no_access'


def test_archived_user_and_anonymous_fallback(shell):
    with pytest.raises(ResolutionError) as error:
        shell['resolver'].resolve(ResolveRequest('demo'), CallerContext(username='leaver'))
    assert error.value.code == 'inactive_user'  # archival wins over prior membership
    anonymous = shell['resolver'].resolve(ResolveRequest('demo'), CallerContext())
    assert anonymous.context['username'] == ''  # anonymous callers still resolve
