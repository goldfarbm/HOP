"""Declarative directory exports; these never activate Houdini search paths."""
from pathlib import PurePosixPath

IDENTITY_VARIABLES = {'PROJ_DIR', 'PROJECT_NAME', 'CONDOR_PROJECT_NAME',
                      'ASSET_TYPE', 'ASSET_CODE', 'ASSET_NAME', 'ASSET_DIR',
                      'MDL_DIR', 'MDL_MDL_DIR', 'EPD_ID', 'SEQ_ID', 'SEQ_CODE',
                      'SEQ_DIR', 'SHOT_ID', 'SHOT_CODE', 'SHOT_DIR', 'TASK_ID', 'TASK_DIR'}
CONTEXTS = ('project', 'selected_workspace', 'shared_workspace', 'episode',
            'sequence', 'shot', 'asset_task', 'shot_task')
NEW_GROUPS = ('episode', 'sequence', 'asset_task', 'shot_task')


def default_mappings():
    project = {'BIN':'bin', 'LOGS':'logs', 'LIB':'lib', 'ANIM':'lib/anim',
               'STOCK':'lib/stock', 'MISC':'misc', 'RND':'rnd', 'OBJECTS':'objects',
               'CLIENT':'client', 'PROMO':'client/promo', 'FTP':'client/ftp',
               'EDT':'edt', 'REF':'ref', 'EPD':'epd',
               **{kind.upper():'objects/'+kind for kind in ('chr','prp','set','loc','efx','sdr')}}
    workspace = {'HIP':'hip', 'TEXTURES':'textures', 'TIF':'textures/tif',
                 'DPT':'textures/dpt', 'TX':'textures/tx', 'PSD':'textures/psd',
                 'OTL':'otl', 'DGN':'dgn', 'WIP':'dgn/wip', 'APP':'dgn/app',
                 'SCENES':'scenes', 'RNDR':'rndr', 'GEO':'rndr/geo',
                 'RIB':'rndr/rib', 'IMAGE':'rndr/image', 'IRC':'rndr/irc',
                 'SHD':'rndr/shd', 'SUBMITS':'rndr/submits',
                 'DELIVERY':'rndr/submits/delivery', 'REF':'ref'}
    rows = []
    for context, mapping, prefix in [('project', project, ''),
                                      ('selected_workspace', workspace, ''),
                                      ('shared_workspace', workspace, 'MDL_')]:
        rows.extend(dict(context=context, variable=prefix+name+'_DIR', directory=path)
                    for name, path in mapping.items())
    # Explicit later rules reproduce the selected-workspace root overrides.
    rows.extend(dict(context='selected_workspace', variable=name+'_DIR', directory=name.lower())
                for name in ('WIP', 'APP'))
    shot = {'HIP':'hip', 'OTL':'otl', 'SCENES':'scenes', 'COMP':'comp',
            'TESTS':'tests', 'GRABS':'grabs', 'VOX':'vox', 'BOARDS':'boards',
            'EDT':'edt', 'TRK':'trk', 'BUILD':'build', 'RNDR':'rndr',
            **{k:v for k,v in workspace.items() if v.startswith('rndr/')}}
    rows.extend(dict(context='shot', variable=name+'_DIR', directory=path) for name,path in shot.items())
    rows.append(dict(context='shot', variable='COMP_DIR', directory='build/cmp'))
    for scope in ('asset_task', 'shot_task'):
        rows.extend(dict(context=scope, variable=name, directory='.') for name in ('HIP_DIR','SCENES_DIR'))
    return rows


def enabled_paths(layout, context):
    """Include implicit parents, but never resurrect disabled mounts/children."""
    group = 'workspace' if context in ('selected_workspace','shared_workspace') else context
    disabled = set(layout['disabled_directories'])
    paths = [p for p in layout['directories'].get(group, []) if group+':'+p not in disabled]
    if group == 'project':
        # Static parents implied by entity patterns are enabled layout directories.
        for kind in layout['asset_types']:
            prefix = []
            for part in layout['patterns']['asset'].replace('{asset_type}', kind).split('/'):
                if '{' in part:
                    break
                prefix.append(part)
            if prefix:
                paths.append('/'.join(prefix))
        for key in ('episode', 'sequence'):
            prefix = []
            for part in layout['patterns'][key].split('/'):
                if not part or '{' in part:
                    break
                prefix.append(part)
            if prefix:
                paths.append('/'.join(prefix))
        blocked = [p.split(':', 1)[1] for p in disabled if p.startswith('project:')]
        paths = [p for p in paths if not any(p == b or p.startswith(b+'/') for b in blocked)]
    if group in ('workspace', 'shot'):
        for mount, child in [('rndr', 'render'), ('textures', 'textures')]:
            if mount in paths and (mount != 'textures' or group == 'workspace'):
                paths.extend(mount+'/'+p for p in layout['directories'][child]
                             if child+':'+p not in disabled)
    result = {'.'}
    for raw in paths:
        path = PurePosixPath(raw)
        result.add(str(path))
        result.update(str(p) for p in path.parents if str(p) != '.')
    return result


def mappings(layout):
    rows = layout.get('export_mappings')
    if rows is None:
        return default_mappings()
    if not all(group in layout['directories'] for group in NEW_GROUPS):
        supplied = {r['context'] for r in rows}
        return rows + [r for r in default_mappings() if r['context'] in ('shot', 'asset_task', 'shot_task') and r['context'] not in supplied]
    return rows
