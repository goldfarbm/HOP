"""Windows provisioning semantics (windows_plan Step 2).

Junction tests are capability-gated: `mklink /J` needs no admin rights, but group
policy may still block it — the helper skips when creation fails. Symlink tests
need SeCreateSymbolicLink (admin or Developer Mode) and skip when unavailable.
UNC creation runs only with HOP_TEST_UNC_ROOT set to a writable share; the live
SMB drill (Step 7) covers real UNC roots.
"""
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from hop.config_repository import ConfigRepository, AdminService
from hop.layouts import starter
from hop.models import ValidationError
from hop.provisioning import Provisioner, ProvisionRequest, contained, resolve
from hop.provisioning import inspect as inspect_path

pytestmark = pytest.mark.skipif(os.name != 'nt', reason='Windows provisioning semantics')

UNC_ROOT = os.environ.get('HOP_TEST_UNC_ROOT', '')


def make_junction(link, target):
    result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip('junction creation unavailable: ' + (result.stderr or result.stdout).strip()[:120])


def symlink_available(directory):
    probe = Path(directory) / 'symlink_probe'
    try:
        os.symlink(str(directory), str(probe))
    except OSError:
        return False
    probe.unlink()
    return True


def scene(tmp_path, root=None, type='film'):
    repo = ConfigRepository(tmp_path / 'config')
    admin = AdminService(repo)
    project = admin.save('projects', dict(name='Example', code='demo', type=type,
                         root=str(root if root is not None else tmp_path / 'production'),
                         layout=starter(type)), 0)
    return repo, admin, project, Provisioner(repo)


def test_full_tree_creation_and_reapply_is_idempotent(tmp_path):
    # The root is handed over in native backslash form and stored canonically.
    repo, admin, project, provisioner = scene(tmp_path)
    assert project['root'] == (tmp_path / 'production').as_posix()
    plan = provisioner.plan(ProvisionRequest(project['id'], 'project'))
    assert not plan.conflicts, plan.conflicts
    report = provisioner.apply(plan)
    assert report.success, report.failed
    assert report.created and not report.skipped
    for raw in report.created:
        assert Path(raw).is_dir(), raw
    again = provisioner.apply(provisioner.plan(ProvisionRequest(project['id'], 'project')))
    assert again.success, again.failed
    assert again.created == []
    assert len(again.skipped) == len(plan.paths)


def test_mkdir_rejects_junction_ancestor(tmp_path):
    root = tmp_path / 'root'; root.mkdir()
    outside = tmp_path / 'outside'; outside.mkdir()
    make_junction(root / 'link', outside)
    # Unresolved path: the component-wise lstat walk must reject the junction.
    with pytest.raises(ValidationError, match='Symlink or junction in path'):
        Provisioner._mkdir(root / 'link' / 'child')


def test_contained_rejects_junction_escape_with_existing_diagnostic(tmp_path):
    root = tmp_path / 'production'; root.mkdir()
    outside = tmp_path / 'outside'; outside.mkdir()
    make_junction(root / 'link', outside)
    with pytest.raises(ValidationError, match='escapes project root'):
        contained(root / 'link' / 'child', resolve(root))


def test_contained_allows_junction_pointing_inside_root(tmp_path):
    root = tmp_path / 'production'; root.mkdir()
    real = root / 'real'; real.mkdir()
    make_junction(root / 'link', real)
    physical = contained(root / 'link' / 'child', resolve(root))
    assert physical == real / 'child'  # resolve() flattens the junction; containment holds


def test_mkdir_rejects_junction_final_entry(tmp_path):
    root = tmp_path / 'root'; root.mkdir()
    outside = tmp_path / 'outside'; outside.mkdir()
    make_junction(root / 'entry', outside)
    with pytest.raises(ValidationError, match='non-directory'):
        Provisioner._mkdir(root / 'entry')


def test_mkdir_creates_missing_and_skips_existing(tmp_path):
    # _mkdir creates only the final component — apply()'s depth ordering guarantees
    # ancestors (a missing ancestor fails here exactly as ENOENT does on POSIX).
    root = tmp_path / 'root'; root.mkdir()
    parent = root / 'missing'
    assert Provisioner._mkdir(parent) is True
    deep = parent / 'deep'
    assert Provisioner._mkdir(deep) is True
    assert deep.is_dir()
    assert Provisioner._mkdir(deep) is False


def test_plan_rejects_junction_project_root(tmp_path):
    real = tmp_path / 'real_root'; real.mkdir()
    make_junction(tmp_path / 'production', real)
    repo, admin, project, provisioner = scene(tmp_path)
    with pytest.raises(ValidationError, match='symlink or junction'):
        provisioner.plan(ProvisionRequest(project['id'], 'project'))


def test_dangling_junction_diagnostic(tmp_path):
    root = tmp_path / 'production'; root.mkdir()
    target = root / 'target'; target.mkdir()
    make_junction(root / 'link', target)
    target.rmdir()  # the junction dangles inside the root: contained() passes, lstat rejects
    with pytest.raises(ValidationError, match='Dangling junction'):
        inspect_path(root / 'link', resolve(root))


def test_case_insensitive_containment_decision4(tmp_path):
    root = tmp_path / 'Production'; root.mkdir()
    (root / 'Sub' / 'Deep').mkdir(parents=True)
    outside = tmp_path / 'Outside'; outside.mkdir()
    anchor = resolve(root)
    # Different case and separator dialects still contain (pathlib equality on
    # Windows is case-insensitive — the decision-#4 policy, verified not rewritten).
    physical = contained(Path(str(tmp_path).upper()) / 'PRODUCTION' / 'sub' / 'DEEP', anchor)
    assert physical == resolve(root / 'Sub' / 'Deep')
    # A genuinely outside path is still rejected despite the case policy.
    with pytest.raises(ValidationError, match='escapes project root'):
        contained(Path(str(outside).upper()), anchor)


@pytest.mark.skipif(not UNC_ROOT, reason='set HOP_TEST_UNC_ROOT to a writable UNC share (Step 7 drill covers live UNC)')
def test_unc_root_creation(tmp_path):
    root = Path(UNC_ROOT) / ('hop_test_' + uuid.uuid4().hex[:8])
    try:
        repo, admin, project, provisioner = scene(tmp_path, root=root)
        plan = provisioner.plan(ProvisionRequest(project['id'], 'project'))
        assert not plan.conflicts, plan.conflicts
        report = provisioner.apply(plan)
        assert report.success, report.failed
        for raw in report.created:
            assert Path(raw).is_dir(), raw
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_symlink_root_rejected_when_privilege_available(tmp_path):
    if not symlink_available(tmp_path):
        pytest.skip('symlink privilege unavailable (admin or Developer Mode)')
    real = tmp_path / 'real'; real.mkdir()
    os.symlink(str(real), str(tmp_path / 'production'))
    repo, admin, project, provisioner = scene(tmp_path)
    with pytest.raises(ValidationError, match='must not be a symlink'):
        provisioner.plan(ProvisionRequest(project['id'], 'project'))
