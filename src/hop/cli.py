"""JSON-only context inspection. No shell commands or process-state changes."""
import argparse
import getpass
import json
import os
from pathlib import Path
import sys
from .config_repository import ConfigRepository
from .models import ValidationError
from .resolution import Resolver, ResolveRequest, CallerContext, ResolutionError, asset_code


class JsonParser(argparse.ArgumentParser):
    def error(self, message):
        raise ResolutionError('invalid_arguments', message)


class UniqueSelector(argparse.Action):
    def __call__(self, parser, namespace, value, option_string=None):
        if getattr(namespace, self.dest, ''):
            raise ResolutionError('invalid_request', 'Specify '+self.dest+' only once.')
        setattr(namespace, self.dest, value)


def run(argv=None, environment=None):
    parser = JsonParser(description='Inspect HOP contexts without changing directories or environment')
    parser.add_argument('--config-dir', type=Path)
    commands = parser.add_subparsers(dest='command', required=True)
    resolve = commands.add_parser('resolve')
    resolve.add_argument('project')
    resolve.add_argument('target', nargs='*', help='Asset code, o or obj CODE [WORKSPACE], TYPE NUMBER, e or epd EPISODE [SEQUENCE [SHOT [TASK]]], or s or seq SEQUENCE [SHOT [TASK]]')
    resolve.add_argument('--username', default='', action=UniqueSelector)
    resolve.add_argument('--workspace', default='', action=UniqueSelector)
    for field in ('episode', 'sequence', 'shot', 'task'):
        resolve.add_argument('--'+field, *({'sequence':['-seq'], 'shot':['-sht']}.get(field, [])), default='', action=UniqueSelector)
    resolve.add_argument('--format', choices=['json'], default='json')
    init = commands.add_parser('init')
    init.add_argument('shell', choices=['bash','zsh','tcsh','powershell'])
    commands.add_parser('projects')
    check = commands.add_parser('check', help='Read-only layout compatibility audit')
    check.add_argument('project')
    assets = commands.add_parser('assets'); assets.add_argument('project')
    for command in ('episodes','sequences','shots'):
        listing = commands.add_parser(command)
        listing.add_argument('project')
        if command != 'episodes': listing.add_argument('--episode', default='')
        if command == 'shots': listing.add_argument('--sequence', default='')
    args = parser.parse_args(argv)
    if args.command == 'init':
        from .shell_integration import initialization
        return {'shell_initialization': initialization(args.shell)}
    repo = ConfigRepository(args.config_dir)
    resolver = Resolver(repo)
    if args.command == 'check':
        from .compatibility import check_project
        output = dict(compatibility=check_project(repo, args.project))
    elif args.command == 'projects':
        output = dict(projects=resolver.list_projects())
    elif args.command == 'assets':
        output = dict(assets=resolver.list_assets(args.project))
    elif args.command in ('episodes','sequences','shots'):
        output = {args.command: resolver.list_structure(args.project, args.command[:-1], getattr(args,'episode',''), getattr(args,'sequence',''))}
    else:
        tokens = args.target
        workspace, code = args.workspace, ''
        if tokens and tokens[0] in ('e','epd','s','seq'):
            names = ('episode','sequence','shot','task') if tokens[0] in ('e','epd') else ('sequence','shot','task')
            if not 2 <= len(tokens) <= len(names)+1:
                raise ResolutionError('invalid_request', 'Supply the episode/sequence and optional shot/task identifiers.')
            for name, value in zip(names, tokens[1:]):
                if getattr(args, name): raise ResolutionError('invalid_request', 'Specify '+name+' only once.')
                setattr(args, name, value)
            tokens = []
        if tokens:
            if tokens[0] in ('o', 'obj') and len(tokens) in (2, 3):
                code = tokens[1]
                if len(tokens)==3:
                    if workspace:
                        raise ResolutionError('invalid_request', 'Specify workspace only once.')
                    workspace = tokens[2]
            elif len(tokens)==1:
                code = tokens[0]
            elif len(tokens)==2 and all(token.isascii() and token.isdigit() for token in tokens):
                if args.sequence or args.shot:
                    raise ResolutionError('invalid_request', 'Do not combine positional and named sequence/shot selectors.')
                args.sequence, args.shot = tokens
            elif len(tokens)==2 and tokens[0] not in ('o', 'obj'):
                project = resolver._project(repo.read(), args.project)
                code = asset_code(project['layout'], *tokens)
            else:
                raise ResolutionError('invalid_request', 'Use an asset code, o or obj CODE [WORKSPACE], or TYPE NUMBER.')
        caller = CallerContext(username=args.username, system_username=getpass.getuser(), environment=dict(os.environ) if environment is None else environment)
        output = resolver.resolve(ResolveRequest(args.project, code, workspace, episode=args.episode, sequence=args.sequence, shot=args.shot, task=args.task), caller).to_dict()
    return output


def main(argv=None):
    try:
        output = run(argv)
        if 'shell_initialization' in output:
            print(output['shell_initialization'], end='')
        else:
            print(json.dumps(dict(success=True, **output), indent=2))
        return 2 if output.get('compatibility', {}).get('compatible') is False else 0
    except (ValidationError, OSError, RuntimeError) as exc:
        error = exc.to_dict() if isinstance(exc, ResolutionError) else dict(code='invalid_request', message=str(exc))
        print(json.dumps(dict(success=False, error=error), indent=2))
        return 1


if __name__ == '__main__':
    sys.exit(main())
