"""Shell wrapper transport: private command files, diagnostics on stderr."""
import argparse
import os
from pathlib import Path
import sys
from . import cli
from .models import ValidationError
from .shell_integration import transition, render, read_state

READ_ONLY = {'check','resolve','projects','assets','episodes','sequences','shots','init','--help','-h'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--shell', required=True, choices=['bash','zsh','tcsh','powershell'])
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    tokens = args.arguments
    if tokens and tokens[0]=='--': tokens=tokens[1:]
    try:
        # Truncate the private transport even for inspection/leave/error requests.
        args.output.write_text('')
        config = os.environ.get('HOP_CONFIG_DIR')
        if tokens[:1]==['--config-dir']:
            if len(tokens)<3: raise ValidationError('Supply --config-dir DIRECTORY and a command or project.')
            config,tokens = tokens[1],tokens[2:]
        prefix = ['--config-dir',config] if config else []
        entering = bool(tokens and tokens[0]=='enter')
        if entering:
            tokens=tokens[1:]
            if not tokens: raise ValidationError('hop enter requires a project.')
        if not entering and (not tokens or tokens[0] in READ_ONLY):
            return cli.main(prefix+(tokens or ['--help']))
        if not entering and tokens[0]=='leave':
            if len(tokens)!=1: raise ValidationError('hop leave takes no context arguments.')
            plan=None
        else:
            plan=cli.run(prefix+['resolve']+tokens, environment=dict(os.environ))
        # Leave returns to the directory recorded when the current context was entered.
        restore_cwd = read_state(dict(os.environ))['cwd'] if plan is None else None
        assignments,unsets=transition(dict(os.environ),plan,cwd=None if plan is None else os.getcwd())
        script=render(args.shell, assignments, unsets, plan['context']['destination'] if plan else restore_cwd)
        if os.name=='nt':
            # utf-8-sig: Windows PowerShell 5.1 reads BOM-less .ps1 as ANSI; pwsh 7
            # accepts the BOM. POSIX builds keep the platform default encoding.
            args.output.write_text(script,encoding='utf-8-sig')
        else:
            args.output.write_text(script)
        if plan:
            for diagnostic in plan['diagnostics']:
                print('HOP: '+diagnostic['message']+(' '+diagnostic['path'] if 'path' in diagnostic else ''),file=sys.stderr)
        return 0
    except (ValidationError,OSError,ValueError,RuntimeError) as exc:
        print('HOP: '+str(exc),file=sys.stderr)
        return 1


if __name__=='__main__':
    sys.exit(main())
