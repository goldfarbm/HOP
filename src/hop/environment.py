"""Validation for literal environment settings (never executable hooks)."""
import os
import re
from .exports import IDENTITY_VARIABLES, default_mappings

SHELL_RESERVED = {
    'PATH','HOME','USER','LOGNAME','SHELL','PWD','OLDPWD','SHLVL','IFS','CDPATH',
    'ENV','BASH_ENV','BASHOPTS','SHELLOPTS','GLOBIGNORE','FPATH','ZDOTDIR',
    'PROMPT_COMMAND','PROMPT','RPROMPT','RPS1','PS0','PS1','PS2','PS3','PS4',
    'HISTFILE','HISTCONTROL','HISTIGNORE','HISTSIZE','HISTFILESIZE','histchars',
}
PREFIXES = ('HOP_', '_HOP_', 'BASH', 'ZSH', 'TCSH', 'LD_', 'DYLD_', 'PYTHON',
            'HOUDINI', 'HFS', 'HSITE', 'HOUDINICUSTOM')


def variable_name(name):
    return isinstance(name, str) and len(name)<=100 and re.fullmatch(r'[A-Z][A-Z0-9_]*', name) is not None


def shell_reserved(name):
    # Windows environment variable names are case-insensitive; the reserved and
    # prefix lists are compared case-insensitively on Windows builds (decision 8).
    if os.name == 'nt':
        name = name.upper()
    return name in SHELL_RESERVED or name.startswith(PREFIXES)


def literal_reserved(name, layout):
    directories = {r['variable'] for r in default_mappings()} | {r['variable'] for r in layout.get('export_mappings', [])}
    if os.name == 'nt':
        name = name.upper()
        directories = {entry.upper() for entry in directories}
    return shell_reserved(name) or name in IDENTITY_VARIABLES | directories
