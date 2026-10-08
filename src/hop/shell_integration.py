"""Pure session transitions and shell-specific, literal command rendering."""
import base64
import json
from pathlib import Path
import shlex
import sys
from .environment import variable_name, shell_reserved
from .models import ValidationError

STATE_VARIABLE = '_HOP_STATE_V1'
MAX_STATE = 65536


def quote(value, shell):
    if '\x00' in value:
        raise ValidationError('Shell values cannot contain NUL.')
    if shell == 'tcsh':
        return "'" + value.replace('!', r'\!').replace("'", "'\\''").replace('\n', '\\\n') + "'"
    return shlex.quote(value)


def _valid_cwd(value):
    return isinstance(value, str) and value.startswith('/') and '\x00' not in value


def read_state(environment):
    raw = environment.get(STATE_VARIABLE)
    if raw is None:
        return {'version':1, 'originals':{}, 'path_entry':None, 'cwd':None}
    try:
        if len(raw)>MAX_STATE:
            raise ValueError()
        state = json.loads(base64.b64decode(raw, validate=True))
        if set(state) not in (
            {'version','originals','path_entry'},
            {'version','originals','path_entry','cwd'},
        ) or state['version']!=1 or not isinstance(state['originals'], dict):
            raise ValueError()
        for name,value in state['originals'].items():
            if not variable_name(name) or shell_reserved(name) or (value is not None and (not isinstance(value,str) or '\x00' in value)):
                raise ValueError()
        entry = state['path_entry']
        if entry is not None and (not isinstance(entry,str) or not entry.startswith('/') or ':' in entry or '\x00' in entry):
            raise ValueError()
        cwd = state.get('cwd')
        if cwd is not None and not _valid_cwd(cwd):
            raise ValueError()
        return {**state, 'cwd':cwd}
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise ValidationError('Invalid HOP session state. Open a fresh shell; no context was applied.') from exc


def transition(environment, plan=None, cwd=None):
    """Compute assignments/restorations without modifying process or filesystem.

    On enter, ``cwd`` (the directory the caller is leaving) is recorded so a
    later leave can return there; legacy state without a recorded cwd leaves
    the caller's directory unchanged."""
    state = read_state(environment)
    originals = dict(state['originals'])
    desired = plan['environment']['set'] if plan is not None else {}
    for name,value in desired.items():
        if not variable_name(name) or shell_reserved(name) or not isinstance(value,str) or '\x00' in value:
            raise ValidationError('Unsafe shell environment assignment: '+str(name))
    assignments, unsets = {}, []
    for name in list(originals):
        if name not in desired:
            value = originals.pop(name)
            if value is None: unsets.append(name)
            else: assignments[name] = value
    for name,value in desired.items():
        if name not in originals:
            originals[name] = environment.get(name)
        assignments[name] = value
    paths = environment['PATH'].split(':') if 'PATH' in environment else []
    if state['path_entry'] in paths:
        paths.remove(state['path_entry'])
    inserted = None
    for entry in reversed(plan['environment'].get('path_prepend', []) if plan else []):
        if not entry.startswith('/') or ':' in entry or '\x00' in entry:
            raise ValidationError('The project bin path cannot be represented safely in PATH (check for a colon).')
        if entry not in paths:
            paths.insert(0, entry)
            inserted = entry
    new_path = ':'.join(paths) if paths else None
    if new_path != environment.get('PATH'):
        if new_path is None: unsets.append('PATH')
        else: assignments['PATH'] = new_path
    if plan is None:
        if STATE_VARIABLE in environment: unsets.append(STATE_VARIABLE)
    else:
        if cwd is not None and not _valid_cwd(cwd):
            raise ValidationError('HOP session state cannot record this working directory.')
        state = {'version':1, 'originals':originals, 'path_entry':inserted, 'cwd':cwd}
        encoded = base64.b64encode(json.dumps(state,ensure_ascii=True,separators=(',',':')).encode()).decode()
        if len(encoded)>MAX_STATE:
            raise ValidationError('HOP session state exceeds 64 KB; reduce the number/size of managed settings.')
        assignments[STATE_VARIABLE] = encoded
    return assignments, sorted(unsets)


def render(shell, assignments, unsets, destination=None):
    if shell not in ('bash','zsh','tcsh'):
        raise ValidationError('Unsupported shell.')
    q = lambda value: quote(value, shell)
    lines = []
    names = sorted(set(assignments) | set(unsets))
    if shell != 'tcsh' and names:
        # Refuse to overwrite readonly or non-exported shell locals. The planner
        # can faithfully capture exported environment values only.
        declaration = 'declare' if shell=='bash' else 'typeset'
        exported = '*x*' if shell=='bash' else 'export*'
        lines += ['for __hop_name in '+' '.join(names)+'; do',
                  '__hop_decl=$(builtin '+declaration+' -p "$__hop_name" 2>/dev/null)',
                  'if [ -n "$__hop_decl" ]; then',
                  '__hop_flags=${__hop_decl#* }', '__hop_flags=${__hop_flags%% *}',
                  'case "$__hop_flags" in -*r*) printf "%s\\n" "HOP: readonly variable $__hop_name; no changes applied." >&2; return 1;; esac']
        if shell == 'bash':
            lines += ['case "$__hop_flags" in -x|--) ;; *) builtin printf "%s\\n" "HOP: unsupported variable attributes for $__hop_name." >&2; return 1;; esac']
        else:
            lines += ['case "$__hop_flags" in -T) if [ "$__hop_name" != PATH ]; then return 1; fi;; -x) ;; -*) builtin printf "%s\\n" "HOP: unsupported variable attributes for $__hop_name." >&2; return 1;; esac']
        check = '"$__hop_flags"' if shell=='bash' else '"$__hop_decl"'
        lines += ['case '+check+' in '+exported+') ;; *) printf "%s\\n" "HOP: export or unset shell-local $__hop_name before applying a context." >&2; return 1;; esac',
                  'fi', 'done']
    if destination:
        if shell=='tcsh':
            lines += ['cd '+q(destination), 'set __hop_apply_status = $status', 'if ( $__hop_apply_status == 0 ) then']
        else:
            lines += ['if builtin cd -- '+q(destination)+'; then']
    for name in unsets:
        lines.append(('unsetenv ' if shell=='tcsh' else 'builtin unset ')+name)
    for name,value in assignments.items():
        lines.append(('setenv '+name+' '+q(value)) if shell=='tcsh' else 'builtin export '+name+'='+q(value))
    if destination:
        if shell=='tcsh': lines += ['endif', 'eval "unset __hop_apply_status; /bin/test $__hop_apply_status = 0"']
        else: lines += ['else', 'return 1', 'fi']
    return '\n'.join(lines)+'\n'


def initialization(shell):
    """Generate a sourceable script bound to this Python installation."""
    python = str(Path(sys.executable).absolute())
    if shell=='tcsh':
        driver = str(Path(__file__).parent/'shell'/'driver.tcsh')
        # The driver takes its interpreter as argv[1], then the user's arguments.
        command = 'source '+quote(driver,'tcsh')+' '+quote(python,'tcsh')+' \\!*'
        return '# HOP tcsh session integration\nalias hop '+quote(command.replace('\\!*','!*'),'tcsh')+'\n'
    q=shlex.quote(python)
    return '''# HOP session integration; source this file. No startup files are modified.
hop() {
    local __hop_file __hop_result __hop_name __hop_decl __hop_flags
    __hop_file=$(/usr/bin/mktemp /tmp/hop-shell.XXXXXXXX) || return 1
    if '''+q+''' -m hop.shell_cli --shell '''+shell+''' --output "$__hop_file" -- "$@"; then
        if builtin source "$__hop_file"; then __hop_result=0; else __hop_result=$?; fi
    else
        __hop_result=$?
    fi
    /bin/rm -f -- "$__hop_file"
    return "$__hop_result"
}
'''
