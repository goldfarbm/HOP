"""Read-only discovery using the saved layout and exact numeric widths."""
from pathlib import Path
from string import Formatter
import re
from .models import ValidationError
from .provisioning import contained, resolve


def discover(project, kind, filters=None):
    root = Path(project['root'])
    anchor = resolve(root)
    if root.is_symlink() or anchor == Path(anchor.anchor):
        raise ValidationError('Configure a real project root before listing directories.')
    layout = project['layout']
    pattern = layout['patterns'][kind]
    if not pattern:
        return []
    filters = filters or {}

    def expression(template):
        chunks, seen = [], set()
        for literal, name, _, _ in Formatter().parse(template):
            chunks.append(re.escape(literal))
            if name:
                value = re.escape(filters[name]) if name in filters else '[0-9]{'+str(layout['padding'][name])+'}'
                chunks.append('(?P='+name+')' if name in seen else '(?P<'+name+'>'+value+')')
                seen.add(name)
        return re.compile(''.join(chunks))

    paths = [root]
    for component in pattern.split('/'):
        regex = expression(component)
        found = []
        for base in paths:
            contained(base, anchor)
            if not base.is_dir():
                continue
            entries = base.iterdir() if '{' in component else [base/component]
            for path in entries:
                if regex.fullmatch(path.name):
                    contained(path, anchor)
                    if path.is_symlink() and not path.exists():
                        raise ValidationError('Dangling symlink: '+path.as_posix())
                    if path.is_dir():
                        found.append(path)
        paths = found
    regex = expression(pattern)
    rows = []
    for path in paths:
        match = regex.fullmatch(path.relative_to(root).as_posix())
        if match:
            rows.append(dict(match.groupdict(), path=path.as_posix()))
    return sorted(rows, key=lambda r: tuple(int(r.get(k, '0')) for k in ('episode','sequence','shot'))+(r['path'],))


def existing_structure(project):
    shots = [{k:v for k,v in row.items() if k!='path'} for row in discover(project, 'shot')]
    sequences = discover(project, 'sequence')
    # Default episodic layouts encode sequence only in the shot folder name.
    sequences = {(r.get('episode', ''), r['sequence']) for r in sequences + shots if 'sequence' in r}
    return {'sequences': [dict(episode=e, sequence=s) for e,s in sorted(sequences)], 'shots': shots}
