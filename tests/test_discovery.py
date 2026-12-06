from pathlib import Path
import pytest
from conftest import require_symlink
from hop.discovery import existing_structure
from hop.layouts import starter
from hop.models import ValidationError


@pytest.mark.parametrize('kind',['film','episodic'])
def test_existing_choices_follow_layout_and_ignore_invalid_names(tmp_path,kind):
    layout=starter(kind)
    root=tmp_path/'production'
    project=dict(root=str(root),layout=layout)
    assert existing_structure(project)=={'sequences':[],'shots':[]}
    for ep,seq,shot in [('0001','002','003'),('0001','002','004'),('0002','010','001')]:
        (root/layout['patterns']['shot'].format(episode=ep,sequence=seq,shot=shot)).mkdir(parents=True,exist_ok=True)
    (root/layout['patterns']['shot'].format(episode='0001',sequence='bad',shot='xyz')).mkdir(parents=True)
    choices=existing_structure(project)
    assert len(choices['shots'])==3
    assert len(choices['sequences'])==2
    assert choices['shots'][0]['sequence']=='002'
    if kind=='episodic':
        assert choices['sequences']==[{'episode':'0001','sequence':'002'},{'episode':'0002','sequence':'010'}]
    else:
        (root/'seq/020').mkdir()
        assert existing_structure(project)['sequences'][-1]['sequence']=='020'


def test_custom_padding_and_containment(tmp_path,can_symlink):
    require_symlink(can_symlink)
    root=tmp_path/'prod';layout=starter('episodic')
    layout['patterns']['sequence']='episodes/{episode}/sequences/{sequence}'
    layout['patterns']['shot']='episodes/{episode}/sequences/{sequence}/shots/{shot}'
    layout['padding'].update(sequence=2,shot=4)
    (root/'episodes/0001/sequences/02/shots/0003').mkdir(parents=True)
    project=dict(root=str(root),layout=layout)
    assert existing_structure(project)['shots']==[dict(episode='0001',sequence='02',shot='0003')]
    outside=tmp_path/'outside';outside.mkdir()
    (root/'episodes/0002').symlink_to(outside)
    with pytest.raises(ValidationError,match='escapes'):existing_structure(project)
