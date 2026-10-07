"""JSON preview and explicit apply CLI for directory creation."""
import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path
from .config_repository import ConfigRepository
from .models import ValidationError
from .provisioning import Provisioner, ProvisionRequest, ProvisionPlan, KINDS


def main():
    parser=argparse.ArgumentParser(description='HOP directory creation: preview first, then apply the saved plan')
    parser.add_argument('--config-dir',type=Path)
    sub=parser.add_subparsers(dest='command',required=True)
    preview=sub.add_parser('preview')
    preview.add_argument('project',help='Project code or ID')
    preview.add_argument('kind',choices=KINDS)
    for name in ('asset_type','asset_number','asset_name','username','episode','sequence','shot','task'):
        preview.add_argument('--'+name.replace('_','-'),default='')
    apply=sub.add_parser('apply');apply.add_argument('plan',type=Path)
    args=parser.parse_args()
    repo=ConfigRepository(args.config_dir); provisioner=Provisioner(repo)
    try:
        if args.command=='preview':
            project=next((p for p in repo.read()['projects'] if args.project in (p['id'],p['code'])),None)
            if not project:raise ValidationError('Project not found.')
            request=ProvisionRequest(project['id'],args.kind,**{f.name:getattr(args,f.name) for f in fields(ProvisionRequest) if f.name not in ('project_id','kind')})
            plan=provisioner.plan(request)
            print(json.dumps(plan.to_dict(),indent=2))
            return 1 if plan.conflicts else 0
        data=json.loads(args.plan.read_text());data['request']=ProvisionRequest(**data['request'])
        report=provisioner.apply(ProvisionPlan(**data))
        print(json.dumps(report.to_dict(),indent=2))
        return 0 if report.success else 1
    except (ValidationError,OSError,ValueError,TypeError,KeyError) as exc:
        print(str(exc),file=sys.stderr);return 1

if __name__=='__main__':
    sys.exit(main())
