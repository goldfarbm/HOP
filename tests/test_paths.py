"""Path-dialect helpers and project-root validation (windows_plan Step 1).

The build fixtures below patch ``os.name`` so both platform branches of the
root validation run on any host; the production gate reads ``os.name`` at call
time (models.project_data).
"""
import os
import pytest
from hop import paths
from hop.layouts import starter
from hop.models import ValidationError, project_data


def project(root):
    return {'name': 'Example', 'code': 'demo', 'type': 'film', 'root': root, 'layout': starter('film')}


@pytest.fixture
def posix_build(monkeypatch):
    monkeypatch.setattr(os, 'name', 'posix')


@pytest.fixture
def windows_build(monkeypatch):
    monkeypatch.setattr(os, 'name', 'nt')


class TestDialectDetection:
    @pytest.mark.parametrize('value', ['/production', '/', '/a/../b'])
    def test_posix_forms(self, value):
        assert paths.is_posix_root(value)
        assert paths.is_absolute_root(value)
        assert not paths.is_windows_root(value)

    @pytest.mark.parametrize('value', [r'C:\production', 'C:/production', r'c:\Production', 'D:/x'])
    def test_drive_absolute_forms(self, value):
        assert paths.is_windows_root(value)
        assert paths.is_absolute_root(value)
        assert not paths.is_posix_root(value)

    @pytest.mark.parametrize('value', [r'\\srv\share\proj', '//srv/share/proj', r'\\srv\share'])
    def test_unc_forms(self, value):
        assert paths.is_windows_root(value)
        assert paths.is_absolute_root(value)

    @pytest.mark.parametrize('value', ['production', 'relative/path', 'C:production', '', 'C'])
    def test_relative_and_bare_forms_rejected(self, value):
        assert not paths.is_absolute_root(value)
        assert not paths.is_windows_root(value)

    @pytest.mark.parametrize('value', [r'\\?\C:\x', r'\\.\C:', '//./share', '//srv'])
    def test_device_namespaces_and_shareless_unc_rejected_as_windows(self, value):
        # '//srv' has no share component; the POSIX dialect still treats it as
        # an absolute path (unchanged behavior), so only the Windows dialect is
        # asserted here.
        assert not paths.is_windows_root(value)


class TestNormalizeRoot:
    @pytest.mark.parametrize('value,expected', [
        (r'C:\Users\me\production', 'C:/Users/me/production'),
        (r'\\srv\share\proj', '//srv/share/proj'),
        ('/production', '/production'),
        ('C:/mixed\\path', 'C:/mixed/path'),
    ])
    def test_backslashes_become_slashes(self, value, expected):
        assert paths.normalize_root(value) == expected


class TestTraversal:
    @pytest.mark.parametrize('value', ['C:/a/../b', r'C:\a\..\b', '//srv/share/../proj', '/../x'])
    def test_detected_in_both_dialects(self, value):
        assert paths.has_parent_traversal(value)

    @pytest.mark.parametrize('value', ['C:/a/b', 'C:/a..b', '//srv/share', '/a/b'])
    def test_absent(self, value):
        assert not paths.has_parent_traversal(value)


class TestValidityPredicates:
    def test_posix_rule_unchanged(self):
        assert paths.is_valid_posix_root('/production')
        assert not paths.is_valid_posix_root('C:/production')
        assert not paths.is_valid_posix_root('production')
        assert not paths.is_valid_posix_root('/a/../b')
        # A backslash is a legal POSIX filename character and stays inside the
        # component, so it is not traversal.
        assert paths.is_valid_posix_root('/a\\..b')

    def test_windows_rule(self):
        assert paths.is_valid_windows_root('C:/production')
        assert paths.is_valid_windows_root('/production')
        assert paths.is_valid_windows_root('//srv/share/proj')
        assert not paths.is_valid_windows_root(r'C:\a\..\b')
        assert not paths.is_valid_windows_root('C:production')
        assert not paths.is_valid_windows_root(r'\\?\C:\x')


class TestCasePolicy:
    def test_same_path_windows_is_case_insensitive(self):
        assert paths.same_path('C:/Proj', 'c:/proj', windows=True)
        assert paths.same_path('/Proj', '/proj', windows=True)

    def test_same_path_posix_is_case_sensitive(self):
        assert not paths.same_path('C:/Proj', 'c:/proj', windows=False)
        assert not paths.same_path('/Proj', '/proj', windows=False)
        assert paths.same_path('/proj', '/proj', windows=False)

    def test_contained_by_respects_component_boundary(self):
        assert paths.contained_by('C:/proj/a/b', 'C:/proj', windows=True)
        assert paths.contained_by('c:/PROJ/a', 'C:/proj', windows=True)
        assert paths.contained_by('C:/proj', 'C:/proj', windows=True)  # the anchor itself
        assert not paths.contained_by('C:/projx/a', 'C:/proj', windows=True)
        assert not paths.contained_by('C:/other', 'C:/proj', windows=True)

    def test_contained_by_posix_case_sensitive(self):
        assert paths.contained_by('/proj/a', '/proj', windows=False)
        assert not paths.contained_by('/Proj/a', '/proj', windows=False)
        assert not paths.contained_by('/projx/a', '/proj', windows=False)
        assert paths.contained_by('/a/b', '/', windows=False)


class TestWindowsBuildRoots:
    """Decision #2/#3: Windows builds accept POSIX-absolute, drive-absolute, and
    UNC roots and store the canonical slash form."""

    @pytest.mark.parametrize('value,stored', [
        (r'C:\Users\me\production', 'C:/Users/me/production'),
        (r'\\srv\share\proj', '//srv/share/proj'),
        ('//srv/share/proj', '//srv/share/proj'),
        ('/posix/absolute', '/posix/absolute'),
        ('C:/production', 'C:/production'),
    ])
    def test_accepted_and_normalized(self, windows_build, value, stored):
        assert project_data(project(value))['root'] == stored

    @pytest.mark.parametrize('value', [
        'production', 'C:production', r'\\?\C:\x', r'C:\..\x', 'C:/a/../b', '/a/../../b',
    ])
    def test_rejected(self, windows_build, value):
        with pytest.raises(ValidationError, match='absolute path without parent traversal'):
            project_data(project(value))

    def test_empty_rejected(self, windows_build):
        with pytest.raises(ValidationError, match='empty'):
            project_data(project(''))


class TestPosixBuildRoots:
    """Decision #2: the POSIX-build contract is byte-identical to before."""

    def test_posix_accepted(self, posix_build):
        assert project_data(project('/production'))['root'] == '/production'

    @pytest.mark.parametrize('value', [
        r'C:\production', 'C:/production', 'production', '/a/../b', '//srv/../share',
    ])
    def test_rejected(self, posix_build, value):
        with pytest.raises(ValidationError, match='absolute path without parent traversal'):
            project_data(project(value))

    def test_backslash_in_posix_root_stored_unnormalized(self, posix_build):
        # A backslash is a legal POSIX filename character: the POSIX build
        # accepts and stores '/a\b' byte-identically, never rewriting it.
        assert project_data(project('/a\\b'))['root'] == '/a\\b'


class TestErrorMessages:
    def test_message_unchanged(self):
        # The historical error text is part of the contract on both builds.
        for build in ('posix', 'nt'):
            with pytest.raises(ValidationError) as info:
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(os, 'name', build)
                    project_data(project('not-a-root'))
            assert str(info.value) == 'Root directory must be an absolute path without parent traversal.'
