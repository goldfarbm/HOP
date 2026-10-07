"""Versioned starter layouts; every caller receives an independent copy."""
from copy import deepcopy
from .exports import default_mappings

RENDER = ['geo', 'image', 'shd', 'rib', 'irc', 'submits/delivery']
TEXTURES = ['psd', 'dpt', 'tif', 'tx', 'iff', 'map', 'jpg']


def starter(kind):
    if kind not in ('film', 'episodic'):
        raise ValueError('Project type must be film or episodic.')
    return deepcopy({
        'template_id': kind + '-default', 'template_revision': 1,
        'name': ('Film' if kind == 'film' else 'Episodic') + ' — Default',
        'project_type': kind,
        'patterns': {
            'asset': 'objects/{asset_type}/{asset_code}_{asset_name}',
            'episode': 'epd/{episode}' if kind == 'episodic' else '',
            'sequence': 'epd/{episode}' if kind == 'episodic' else 'seq/{sequence}',
            'shot': 'epd/{episode}/{sequence}_{shot}' if kind == 'episodic' else 'seq/{sequence}/{sequence}_{shot}',
            'workspace': 'mdl', 'user_workspace': 'mdl.{username}', 'task': 'build/{task}', 'asset_task': '{task}',
        },
        'padding': {'asset': 5, 'episode': 4, 'sequence': 3, 'shot': 3},
        'asset_types': ['chr', 'prp', 'set', 'loc', 'efx', 'sdr'], 'asset_tasks': [], 'shot_tasks': [],
        'directories': {
            'project': ['bin', 'logs', 'lib/anim', 'lib/stock', 'objects', 'ref', 'edt', 'misc', 'luts', 'rnd', 'client/ftp', 'client/promo'],
            'workspace': ['hip', 'otl', 'scenes/master', 'ref', 'dgn/wip', 'dgn/app', 'textures', 'rndr'],
            'shot': ['hip', 'otl', 'scenes', 'comp', 'tests', 'grabs', 'vox', 'boards', 'edt', 'trk', 'rndr'],
            'render': RENDER, 'textures': TEXTURES,
            'episode': [], 'sequence': [], 'asset_task': [], 'shot_task': [],
        },
        'disabled_directories': [],
        'export_mappings': default_mappings(),
        'environment_settings': [],
    })


def preview(layout):
    """Structural examples only; do not inspect or create production paths."""
    sections = []
    disabled = set(layout['disabled_directories'])
    for group in layout['directories']:
        paths = [p for p in layout['directories'][group] if group + ':' + p not in disabled]
        tree = {}
        for path in paths:
            node = tree
            for part in path.split('/'):
                node = node.setdefault(part, {})
        lines = []
        def walk(node, indent=''):
            for name in sorted(node):
                lines.append(indent + name + '/')
                walk(node[name], indent + '  ')
        walk(tree)
        sections.append((group, '\n'.join(lines) or '(no enabled directories)'))
    return sections


def allowed_tasks(layout, scope):
    """Old task lists retain their original shot-only meaning."""
    return layout.get('asset_tasks', []) if scope == 'asset' else layout.get('shot_tasks', layout.get('tasks', []))
