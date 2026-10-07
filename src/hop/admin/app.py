"""Loopback-only web application for Phase 1 configuration."""
import argparse
import errno
import json
import secrets
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from ..config_repository import ConfigRepository, AdminService
from ..credentials import AuthorizationError, LockedOutError, SECRET_NAME, read_session_secret
from ..layouts import starter, preview, allowed_tasks
from ..models import ValidationError, ConflictError
from ..provisioning import Provisioner, ProvisionRequest, ProvisionPlan, KINDS
from ..discovery import existing_structure
from .folder_picker import choose_folder
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired


def create_app(config_directory=None):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=1_000_000,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Strict')
    repository = ConfigRepository(config_directory)
    service = AdminService(repository)
    app.extensions['repository'] = repository
    app.extensions['admin_service'] = service
    provisioner = Provisioner(repository)

    def load_secret():
        # None before bootstrap; malformed content raises ValidationError (fail closed).
        return read_session_secret(repository.directory)

    # Persistent secret when present; random fallback only for the pre-bootstrap setup window.
    app.config['SECRET_KEY'] = load_secret() or secrets.token_hex(32)

    def has_secret():
        return (repository.directory / SECRET_NAME).is_file()

    signer = URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='directory-plans')

    def refresh_signer():
        # Re-sign with the freshly written persistent secret so tokens and
        # session cookies share the current SECRET_KEY after bootstrap.
        nonlocal signer
        app.config['SECRET_KEY'] = load_secret()
        signer = URLSafeTimedSerializer(app.config['SECRET_KEY'], salt='directory-plans')

    @app.before_request
    def local_request():
        host = urlsplit('http://' + request.host).hostname
        if host not in ('localhost', '127.0.0.1', '::1'):
            abort(400, 'Use localhost or 127.0.0.1 to access HOP.')
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        if request.method == 'POST':
            if not secrets.compare_digest(request.form.get('csrf', ''), session['csrf']):
                abort(400, 'This form has expired. Reload the page and try again.')
            origin = request.headers.get('Origin')
            if origin and origin != request.host_url.rstrip('/'):
                abort(400, 'Cross-origin writes are not permitted.')
        if request.endpoint in ('static', 'login', 'setup'):
            return
        if not has_secret():
            return redirect(url_for('setup'))
        user_id = session.get('user_id')
        epoch = session.get('epoch')
        if not isinstance(user_id, str) or type(epoch) is not int:
            flash('Sign in to continue.')
            return redirect(url_for('login'))
        try:
            g.actor = service.authorize(user_id, epoch)
        except AuthorizationError as exc:
            session.clear()
            flash(str(exc))
            return redirect(url_for('login'))

    @app.after_request
    def headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.errorhandler(ValidationError)
    def invalid(error):
        return render_template('error.html', message=str(error)), 409 if isinstance(error, ConflictError) else 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template('error.html', message=error.description), 403

    @app.errorhandler(OSError)
    def storage_error(error):
        app.logger.exception('Configuration storage error')
        return render_template('error.html', message='Configuration could not be read or saved. Check folder permissions and available disk space. No success has been reported; reload to inspect the current revision.'), 500

    @app.context_processor
    def globals_():
        actor = getattr(g, 'actor', None)
        return {'config_path': str(repository.path), 'csrf': session.get('csrf'),
                'signed_in_user': session.get('user'), 'signed_in_role': actor.get('role') if actor else None,
                'is_admin': bool(actor) and actor.get('role') == 'Administrator'}

    def revision():
        try:
            return int(request.form['revision'])
        except (KeyError, ValueError):
            raise ValidationError('Missing or invalid configuration revision.')

    def find(state, collection, record_id):
        record = next((r for r in state[collection] if r['id'] == record_id), None)
        if not record:
            abort(404)
        return record

    def member_role(project, user_id):
        """The user's project role (supervisor/lead/artist), or None if not a member."""
        entry = next((m for m in project.get('members', []) if m['user'] == user_id), None)
        return entry['role'] if entry else None

    def require_admin():
        """Admin-only guard (the session gate already passed); 403 otherwise."""
        if g.actor.get('role') != 'Administrator':
            abort(403, 'This action is limited to Administrators.')
        return g.actor

    def require_admin_or_self(record_id):
        """Admins manage any account; a user may act on their own account (password self-service)."""
        if g.actor.get('role') == 'Administrator' or record_id == g.actor['id']:
            return g.actor
        abort(403, 'This action is limited to Administrators.')

    def require_project(project_id):
        """Admin or a member of that active project, per the shared service rule."""
        try:
            return service.authorize_project(session['user_id'], session['epoch'], project_id)
        except AuthorizationError as exc:
            abort(403, str(exc))

    def require_supervisor_or_lead(project, actor, verb):
        """Provisioning-grade actions: Admin, or a supervisor/lead of the project."""
        if actor.get('role') != 'Administrator' and member_role(project, actor['id']) not in ('supervisor', 'lead'):
            abort(403, 'Only Supervisors and Leads can ' + verb + '.')

    @app.route('/setup', methods=['GET', 'POST'])
    def setup():
        if has_secret():
            abort(404)
        revision_value = repository.read()['revision']
        values = None
        error = None
        status = 200
        if request.method == 'POST':
            values = {key: request.form.get(key, '') for key in ('username', 'display_name', 'password', 'confirm')}
            revision_value = revision()
            try:
                if values['password'] != values['confirm']:
                    raise ValidationError('Passwords do not match.')
                record = service.bootstrap_admin(values['username'], values['display_name'], values['password'], revision_value)
            except ValidationError as exc:
                error = str(exc)
                status = 409 if isinstance(exc, ConflictError) else 400
                record = None
            if record is not None:
                refresh_signer()
                session.update(user=record['username'], user_id=record['id'], epoch=record['session_epoch'])
                flash('Administrator created. You are signed in.', 'success')
                return redirect(url_for('home'))
        return render_template('setup.html', revision=revision_value, values=values, error=error), status

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if not has_secret():
            return redirect(url_for('setup'))
        if request.method == 'GET' and isinstance(session.get('user_id'), str) and type(session.get('epoch')) is int:
            try:
                service.authorize(session['user_id'], session['epoch'])
                return redirect(url_for('home'))
            except AuthorizationError:
                session.clear()
        values = None
        error = None
        status = 200
        if request.method == 'POST':
            values = {key: request.form.get(key, '') for key in ('username', 'password')}
            try:
                record = service.verify_login(values['username'], values['password'])
            except LockedOutError as exc:
                error = str(exc)
                status = 409
                record = None
            except ValidationError as exc:
                error = str(exc)
                status = 400
                record = None
            if record is not None:
                session.update(user=record['username'], user_id=record['id'], epoch=record.get('session_epoch', 0))
                flash('Signed in as ' + record['username'] + '.', 'success')
                return redirect(url_for('home'))
        return render_template('login.html', values=values, error=error), status

    @app.post('/logout')
    def logout():
        session.clear()
        session['csrf'] = secrets.token_urlsafe(32)
        flash('Signed out.', 'success')
        return redirect(url_for('login'))

    @app.get('/')
    def home():
        state = repository.read()
        actor = g.actor
        is_admin = actor.get('role') == 'Administrator'
        projects = state['projects'] if is_admin else [
            p for p in state['projects']
            if p['status'] == 'active' and member_role(p, actor['id']) is not None]
        return render_template('home.html', state=state, projects=projects, is_admin=is_admin)

    @app.get('/<collection>')
    def listing(collection):
        if collection not in ('projects', 'users'):
            abort(404)
        state = repository.read()
        archived = request.args.get('status') == 'archived'
        actor = g.actor
        is_admin = actor.get('role') == 'Administrator'
        records = [r for r in state[collection] if r['status'] == ('archived' if archived else 'active')]
        project_roles = None
        if collection == 'users':
            if not is_admin:
                abort(403, 'User management is limited to Administrators.')
        else:
            if not is_admin:
                # Non-admins see only their active projects (no archive access).
                records = [] if archived else [r for r in records if member_role(r, actor['id']) is not None]
            project_roles = {p['id']: member_role(p, actor['id']) for p in state['projects']}
        return render_template('listing.html', collection=collection, records=records, archived=archived, state=state,
                               is_admin=is_admin, project_roles=project_roles)

    @app.post('/folder-picker')
    def folder_picker():
        try:
            return {'path': choose_folder()}
        except RuntimeError as exc:
            return {'error': str(exc)}, 503

    @app.route('/projects/new', methods=['GET', 'POST'])
    @app.route('/projects/<record_id>', methods=['GET', 'POST'])
    def project(record_id=None):
        state = repository.read()
        record = find(state, 'projects', record_id) if record_id else None
        if record is not None:
            require_project(record_id)
        if request.method == 'POST':
            require_admin()
        kind = request.args.get('type', 'film')
        if kind not in ('film', 'episodic'):
            abort(400)
        value = record or {'name': '', 'code': '', 'root': '', 'type': kind, 'layout': starter(kind), 'status': 'active'}
        error = None
        status = 200
        form_revision = state['revision']
        if request.method == 'POST':
            form_revision = revision()
            layout = None
            try:
                layout = json.loads(request.form.get('layout', ''))
                value = {key: request.form.get(key, '') for key in ('name', 'code', 'root', 'type')}
                value.update(layout=layout, status=record['status'] if record else 'active')
                service.save('projects', {k: value[k] for k in ('name','code','root','type','layout')}, form_revision, record_id)
                flash('Project configuration saved. No production directories were changed.', 'success')
                return redirect(url_for('listing', collection='projects'))
            except (ValidationError, json.JSONDecodeError) as exc:
                error = str(exc)
                status = 409 if isinstance(exc, ConflictError) else 400
                # Keep typed form values and JSON available for correcting an invalid submission.
                value = {key: request.form.get(key, '') for key in ('name', 'code', 'root', 'type')}
                value.update(layout=layout if isinstance(layout, dict) else starter(kind), status=record['status'] if record else 'active')
        layout_json = request.form.get('layout') if request.method == 'POST' else json.dumps(value['layout'], indent=2)
        actor = g.actor
        can_manage = bool(record) and record['status'] == 'active' and (
            actor.get('role') == 'Administrator' or member_role(record, actor['id']) in ('supervisor', 'lead'))
        return render_template('project.html', value=value, record=record, revision=form_revision,
                               error=error, layout_json=layout_json, is_admin=actor.get('role') == 'Administrator',
                               can_manage=can_manage, starters={k: starter(k) for k in ('film','episodic')}), status

    @app.route('/users/new', methods=['GET', 'POST'])
    @app.route('/users/<record_id>', methods=['GET', 'POST'])
    def user(record_id=None):
        actor = g.actor
        if actor.get('role') != 'Administrator':
            # Non-admins get a read-only view of their own account (password self-service);
            # all user-record management, including editing oneself, stays Admin-only.
            if record_id is None or record_id != actor['id'] or request.method == 'POST':
                abort(403, 'User management is limited to Administrators.')
        state = repository.read()
        record = find(state, 'users', record_id) if record_id else None
        value = record or {'username':'', 'display_name':'', 'email':'', 'system_username':'', 'role':'User', 'status':'active'}
        error = None
        status = 200
        form_revision = state['revision']
        if request.method == 'POST':
            value = {key: request.form.get(key, '') for key in ('username','display_name','email','system_username','role')}
            value['status'] = record['status'] if record else 'active'
            form_revision = revision()
            try:
                service.save('users', {k: value[k] for k in ('username','display_name','email','system_username','role')}, form_revision, record_id)
                flash('User configuration saved.', 'success')
                return redirect(url_for('listing', collection='users'))
            except ValidationError as exc:
                error = str(exc)
                status = 409 if isinstance(exc, ConflictError) else 400
        return render_template('user.html', value=value, record=record, revision=form_revision, error=error), status

    @app.post('/users/<record_id>/password/set')
    def password_set(record_id):
        require_admin_or_self(record_id)
        state = repository.read()
        record = find(state, 'users', record_id)
        error = None
        status = 200
        try:
            password = request.form.get('password', '')
            if password != request.form.get('confirm', ''):
                raise ValidationError('Passwords do not match.')
            service.set_password(record_id, password, revision())
            flash('Password set. The user can now sign in to the Administrator.', 'success')
            return redirect(url_for('user', record_id=record_id))
        except ValidationError as exc:
            error = str(exc)
            status = 409 if isinstance(exc, ConflictError) else 400
        return render_template('user.html', value=record, record=record, revision=state['revision'], error=error), status

    @app.post('/users/<record_id>/password/change')
    def password_change(record_id):
        require_admin_or_self(record_id)
        state = repository.read()
        record = find(state, 'users', record_id)
        error = None
        status = 200
        try:
            password = request.form.get('password', '')
            if password != request.form.get('confirm', ''):
                raise ValidationError('Passwords do not match.')
            service.change_password(record_id, request.form.get('current', ''), password, revision())
            flash('Password changed. Every session for this user was signed out.', 'success')
            return redirect(url_for('user', record_id=record_id))
        except ValidationError as exc:
            error = str(exc)
            status = 409 if isinstance(exc, ConflictError) else 400
        return render_template('user.html', value=record, record=record, revision=state['revision'], error=error), status

    @app.post('/users/<record_id>/password/reset')
    def password_reset(record_id):
        # Reset is Administrator-only, even on their own account: it exists to
        # restore an account whose owner cannot supply the current password.
        require_admin()
        state = repository.read()
        record = find(state, 'users', record_id)
        error = None
        status = 200
        try:
            password = request.form.get('password', '')
            if password != request.form.get('confirm', ''):
                raise ValidationError('Passwords do not match.')
            service.reset_password(record_id, password, revision())
            flash('Password reset. The user can sign in with the new password; every previous session was signed out.', 'success')
            return redirect(url_for('user', record_id=record_id))
        except ValidationError as exc:
            error = str(exc)
            status = 409 if isinstance(exc, ConflictError) else 400
        return render_template('user.html', value=record, record=record, revision=state['revision'], error=error), status

    @app.route('/<collection>/<record_id>/archive', methods=['GET','POST'])
    def archive(collection, record_id):
        if collection not in ('users','projects'):
            abort(404)
        require_admin()
        state = repository.read()
        record = find(state, collection, record_id)
        if request.method == 'POST':
            service.archive(collection, record_id, revision())
            flash('Record archived. Its identifier remains reserved.', 'success')
            return redirect(url_for('listing', collection=collection))
        return render_template('archive.html', record=record, collection=collection, revision=state['revision'])

    @app.route('/projects/<record_id>/directories', methods=['GET', 'POST'])
    def directories(record_id):
        state = repository.read()
        project = find(state, 'projects', record_id)
        actor = require_project(record_id)
        if project['status'] != 'active':
            raise ValidationError('Archived projects cannot create directories.')
        if request.method == 'POST' and request.form.get('action') == 'apply':
            require_supervisor_or_lead(project, actor, 'create directories.')
        values = {key: request.form.get(key, '') for key in ('asset_type','asset_number','asset_name','username','episode','sequence','shot','task')}
        kind = request.form.get('kind', 'project')
        if kind == 'task': kind = 'shot_task'
        plan = report = token = error = None
        status = 200
        if request.method == 'POST':
            try:
                if request.form.get('action') == 'apply':
                    data = signer.loads(request.form.get('plan_token',''), max_age=1800)
                    data['request'] = ProvisionRequest(**data['request'])
                    if data['request'].project_id != record_id:
                        raise ValidationError('Plan belongs to a different project.')
                    plan = ProvisionPlan(**data)
                    report = provisioner.apply(plan, actor=(session['user_id'], session['epoch']))
                    kind = plan.request.kind
                    values = {key: getattr(plan.request,key) for key in values}
                    status = 200 if report.success else 409
                else:
                    plan = provisioner.plan(ProvisionRequest(record_id, kind, **values))
                    if not plan.conflicts:
                        token = signer.dumps(plan.to_dict())
            except (BadSignature, SignatureExpired):
                error = 'Preview expired or invalid. Generate a new preview.'
                status = 409
            except AuthorizationError as exc:
                session.clear()
                flash(str(exc))
                return redirect(url_for('login'))
            except ValidationError as exc:
                error = str(exc)
                status = 409 if isinstance(exc, ConflictError) else 400
        choices = {'sequences': [], 'shots': []}
        discovery_error = None
        try:
            choices = existing_structure(project)
        except (ValidationError, OSError) as exc:
            discovery_error = 'Existing directories could not be listed: ' + str(exc)
        can_apply = actor.get('role') == 'Administrator' or member_role(project, actor['id']) in ('supervisor', 'lead')
        return render_template('directories.html', choices=choices, discovery_error=discovery_error, project=project, users=[u for u in state['users'] if u['status']=='active'],
                               task_lists={scope: allowed_tasks(project['layout'], scope) for scope in ('asset', 'shot')}, kinds=[k for k in KINDS if k != 'task'], kind='shot_task' if kind == 'task' else kind, values=values, plan=plan, report=report, token=token, error=error, can_apply=can_apply), status

    @app.route('/projects/<record_id>/members', methods=['GET', 'POST'])
    def project_members(record_id):
        state = repository.read()
        project = find(state, 'projects', record_id)
        actor = require_project(record_id)
        if project['status'] != 'active':
            abort(403, 'Archived projects are read-only; membership cannot change.')
        require_supervisor_or_lead(project, actor, 'manage members.')
        members = {m['user']: m['role'] for m in project.get('members', [])}
        users = [u for u in state['users'] if u['status'] == 'active']
        error = None
        status = 200
        if request.method == 'POST':
            try:
                assignment = []
                for entry in users:
                    role = request.form.get('role_' + entry['id'], '')
                    if role:
                        assignment.append({'user': entry['id'], 'role': role})
                service.set_project_members(record_id, assignment, revision())
                flash('Project membership saved.', 'success')
                return redirect(url_for('project_members', record_id=record_id))
            except ValidationError as exc:
                error = str(exc)
                status = 409 if isinstance(exc, ConflictError) else 400
        return render_template('project_members.html', project=project, users=users, members=members,
                               revision=state['revision'], error=error), status

    @app.get('/templates')
    def templates():
        return render_template('templates.html', templates=[(k, starter(k), preview(starter(k))) for k in ('film','episodic')])

    return app


DEFAULT_PORT = 8765


def build_parser():
    parser = argparse.ArgumentParser(description='HOP local Administrator')
    parser.add_argument('--port', type=int, default=DEFAULT_PORT)
    parser.add_argument('--config-dir', type=Path, help='Override the source-adjacent configuration folder')
    return parser


def _port_in_use(port):
    """Report a taken port and suggest an alternative (owner decision #5)."""
    print('HOP Admin could not start: 127.0.0.1:%d is already in use.' % port, file=sys.stderr)
    print('Stop the program using that port, or start HOP on a different port, for example:', file=sys.stderr)
    print('    hop-admin --port %d' % (port + 1), file=sys.stderr)
    sys.exit(1)


def main():
    args = build_parser().parse_args()
    # Fail fast with an actionable message when the loopback port is taken;
    # Werkzeug otherwise swallows the bind error with a generic notice.
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(('127.0.0.1', args.port))
    except OSError:
        _port_in_use(args.port)
    finally:
        probe.close()
    try:
        create_app(args.config_dir).run(host='127.0.0.1', port=args.port, debug=False)
    except OSError as error:
        # Safety net if the port was taken between the probe and the bind.
        if error.errno == errno.EADDRINUSE:
            _port_in_use(args.port)
        raise

if __name__ == '__main__':
    main()