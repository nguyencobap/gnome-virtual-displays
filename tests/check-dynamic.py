#!/usr/bin/python3
"""Exercise real virtual displays on an isolated headless Mutter and PipeWire."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import sys
from gi.repository import Gio, GLib

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'extension/helpers'))
from layout import monitor_config
assert 'teamviewer-2k-test-bus-' in os.environ['XDG_RUNTIME_DIR'], 'Run through check-ui.py to isolate the session'
os.environ.update(GSETTINGS_BACKEND='keyfile', LIBGL_ALWAYS_SOFTWARE='1')
subprocess.run(['gsettings', 'set', 'org.gnome.desktop.interface', 'enable-animations', 'false'], check=True)
with tempfile.TemporaryDirectory(prefix='virtual-displays-native-') as temporary:
    log = (Path(temporary)/'native.log').open('w+')
    shell = subprocess.Popen(['gnome-shell','--headless','--no-x11','--wayland-display=virtual-displays-native',
                              '--virtual-monitor=1920x1080','--virtual-monitor=1280x1024'],stdout=log,stderr=log)
    pipewire = subprocess.Popen(['pipewire'],stdout=log,stderr=log)
    # Link video streams without opening the host's audio, Bluetooth or camera devices.
    policy = subprocess.Popen(['wireplumber','-p','policy'],stdout=log,stderr=log)
    helper = None
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    def state():
        return bus.call_sync('org.gnome.Mutter.DisplayConfig','/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig','GetCurrentState',None,None,0,3000,None).unpack()
    def view():
        data = state()
        modes = {spec[0]: next((tuple(mode[1:3]) for mode in choices if mode[6].get('is-current')),None)
                 for spec,choices,_properties in data[1]}
        return [(tuple(item[:5]),tuple((spec[0],modes[spec[0]]) for spec in item[5])) for item in data[2]]
    def wait(check, timeout=20):
        deadline=time.monotonic()+timeout
        value=None
        while time.monotonic()<deadline:
            assert shell.poll() is None,'Private Shell exited'
            if helper is not None and helper.poll() is not None:
                raise AssertionError(f'Helper exited: {helper.returncode}')
            try:
                value=view()
                if check(value):return value
            except GLib.Error:pass
            time.sleep(.05)
        raise AssertionError(f'Timed out waiting for private display layout: {value!r}')
    try:
        baseline=wait(lambda data:len(data)==2)
        initial=state()
        config=monitor_config(initial)
        chosen=config[1][5][0][0]
        config=[(*item[:4],index==1,item[5]) for index,item in enumerate(config)]
        config=sorted(config,key=lambda item:not item[4])
        bus.call_sync('org.gnome.Mutter.DisplayConfig','/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig','ApplyMonitorsConfig',
            GLib.Variant('(uua(iiduba(ssa{sv}))a{sv})',(initial[0],1,config,
                {'layout-mode':GLib.Variant('u',initial[3]['layout-mode'])})),None,0,3000,None)
        baseline=wait(lambda data:len(data)==2 and any(item[4] and any(spec[0]==chosen for spec in specs)
            for item,specs in data))
        connectors=[spec[0] for _item,specs in baseline for spec in specs]
        helper=subprocess.Popen(['python3',str(root/'extension/helpers/virtual-monitor.py'),'--parent-pipe'],
            stdin=subprocess.PIPE,stdout=log,stderr=log)
        helper.stdin.close()
        assert helper.wait(timeout=15)==0
        helper=None
        wait(lambda data:data==baseline)
        print('PASS: startup cancellation restores the baseline layout',flush=True)
        cases=[
            [dict(width=1600,height=900,replace='',primary=False),dict(width=1024,height=768,replace='',primary=False),
             dict(width=1280,height=720,replace='',primary=True)],
            [dict(width=2560,height=1440,replace=connectors[0],primary=True)],
            [dict(width=1280,height=720,replace=connectors[0],primary=False),
             dict(width=1600,height=900,replace=connectors[1],primary=True)]
        ]
        for index, displays in enumerate(cases):
            replaced={d['replace'] for d in displays if d['replace']}
            previous_on = (Path(temporary)/'native.log').read_text().count('{"state":"on"}')
            helper=subprocess.Popen(['python3',str(root/'extension/helpers/virtual-monitor.py'),'--parent-pipe'],
                env=dict(os.environ,VIRTUAL_DISPLAYS_CONFIG=json.dumps(displays)),stdin=subprocess.PIPE,stdout=log,stderr=log)
            expected=len(baseline)-len(replaced)+len(displays)
            current=wait(lambda data:len(data)==expected and len([spec for _item,specs in data for spec in specs if spec[0] not in connectors])==len(displays))
            expected_sizes=sorted((d['width'],d['height']) for d in displays)
            deadline=time.monotonic()+15
            while True:
                current=view()
                actual=sorted(size for _item,specs in current for connector,size in specs if connector not in connectors)
                ready=(Path(temporary)/'native.log').read_text().count('{"state":"on"}') > previous_on
                if actual==expected_sizes and ready:break
                assert time.monotonic()<deadline,(actual,expected_sizes)
                time.sleep(.05)
            assert sum(item[4] for item,_specs in current)==1
            selected = next((i for i,d in enumerate(displays) if d['primary']), None)
            if selected is not None:
                primary_size=next(spec[1] for item,specs in current if item[4] for spec in specs)
                assert primary_size==(displays[selected]['width'],displays[selected]['height'])
            if not replaced:
                assert all(any(item[:4] == active[:4] and specs == active_specs
                               for active,active_specs in current) for item,specs in baseline), 'Append changed physical layout'
            # A viewer querying monitors before starting its remote session sees the prepared resolution.
            remote, = bus.call_sync('org.gnome.Mutter.RemoteDesktop','/org/gnome/Mutter/RemoteDesktop',
                'org.gnome.Mutter.RemoteDesktop','CreateSession',None,None,0,3000,None).unpack()
            assert view()==current
            bus.call_sync('org.gnome.Mutter.RemoteDesktop',remote,'org.gnome.Mutter.RemoteDesktop.Session',
                'Start',None,None,0,3000,None)
            bus.call_sync('org.gnome.Mutter.RemoteDesktop',remote,'org.gnome.Mutter.RemoteDesktop.Session',
                'Stop',None,None,0,3000,None)
            assert view()==current, 'Remote disconnect must not remove manually enabled displays'
            if index == len(cases)-1:
                helper.kill();helper.wait(timeout=5)
                subprocess.run(['python3',str(root/'extension/helpers/virtual-monitor.py'),'--restore'],check=True,stdout=log,stderr=log)
            else:
                helper.stdin.close()
                assert helper.wait(timeout=15)==0
            helper=None
            wait(lambda data:data==baseline)
            assert not (Path(os.environ['XDG_RUNTIME_DIR'])/'teamviewer-virtual-monitor.json').exists()
            print('PASS: real Mutter/PipeWire',[(d['width'],d['height'],d['replace']) for d in displays],flush=True)
    except BaseException:
        log.flush();log.seek(0);print(log.read()[-20000:],flush=True);raise
    finally:
        if helper and helper.poll() is None:
            helper.stdin.close()
            try:helper.wait(timeout=15)
            except subprocess.TimeoutExpired:helper.kill();helper.wait()
        shell.terminate();pipewire.terminate()
        policy.terminate()
        for process in [shell,pipewire,policy]:
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        log.close()
