#!/usr/bin/python3
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

source=Path(__file__).resolve().parents[1]/'extension/helpers/check-dependencies.py'
spec=importlib.util.spec_from_file_location('dependencies',source)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
release={'ID':'ubuntu','ID_LIKE':'debian','PRETTY_NAME':'Ubuntu test'}

def present(name):
    return '/usr/bin/'+name if name in ['pipewire','wireplumber','systemctl'] else None

fake_gst=SimpleNamespace(init=lambda _args:None,ElementFactory=SimpleNamespace(find=lambda name:object()))
fake_gi=SimpleNamespace(require_version=lambda *_args:None)
with patch.dict(sys.modules,{'gi':fake_gi,'gi.repository':SimpleNamespace(Gst=fake_gst)}), \
     patch.object(module.shutil,'which',side_effect=present), \
     patch.object(module.Path,'stat',return_value=SimpleNamespace(st_mode=0o140600)), \
     patch.object(module.platform,'freedesktop_os_release',return_value=release), \
     patch.dict(module.os.environ,{'XDG_RUNTIME_DIR':'/private-runtime','PIPEWIRE_REMOTE':'pipewire-0'}):
    assert module.check_dependencies()['issues']==[]
    fake_gst.ElementFactory.find=lambda name:None if name=='pipewiresrc' else object()
    report=module.check_dependencies()
    assert [issue['id'] for issue in report['issues']]==['pipewiresrc']
    assert report['commands']==[dict(title='Install required packages',command='sudo apt update && sudo apt install gstreamer1.0-pipewire')]
    fake_gst.ElementFactory.find=lambda _name:None
    assert {issue['id'] for issue in module.check_dependencies()['issues']}=={'pipewiresrc','fakesink'}
    with patch.dict(sys.modules,{'gi':None}):
        report=module.check_dependencies()
        assert [issue['id'] for issue in report['issues']]==['pygobject']
        assert 'python3-gi' in report['commands'][0]['command']
    with patch.object(fake_gi,'require_version',side_effect=ValueError('Missing Gst typelib')):
        assert module.check_dependencies()['issues'][0]['id']=='gstreamer'
    fake_gst.ElementFactory.find=lambda _name:object()
    with patch.object(module.shutil,'which',side_effect=lambda name:'/usr/bin/systemctl' if name=='systemctl' else None), \
         patch.object(module.Path,'stat',side_effect=FileNotFoundError()):
        report=module.check_dependencies()
        assert {issue['id'] for issue in report['issues']}=={'pipewire','session-manager','pipewire-service'}
        assert 'pipewire wireplumber' in report['commands'][0]['command']
        assert report['commands'][1]['command']=='systemctl --user start pipewire wireplumber'
    with patch.object(module.shutil,'which',side_effect=lambda name:'/usr/bin/'+name if name in ['pipewire','pipewire-media-session'] else None):
        assert module.check_dependencies()['issues']==[], 'An alternative session manager must be accepted'
for release,expected in [({'ID':'fedora'},'sudo dnf install pipewire-gstreamer'),
                         ({'ID':'manjaro','ID_LIKE':'arch'},'sudo pacman -S --needed gst-plugin-pipewire')]:
    commands=module.installation_commands([{'id':'pipewiresrc'}],release)
    assert commands[0]['command']==expected
assert module.installation_commands([{'id':'pipewiresrc'}],{'ID':'unknown'})==[]
print('PASS: healthy runtime, missing GI/Gst/elements, PipeWire/manager/socket, distro commands and alternative session manager')
