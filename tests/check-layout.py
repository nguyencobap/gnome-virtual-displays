#!/usr/bin/python3
"""Guarded live display test: no TeamViewer viewer or existing virtual display may be active."""
import os
from pathlib import Path
import subprocess
import time
from gi.repository import Gio

root = Path(__file__).resolve().parents[1]
assert os.environ.get('VIRTUAL_DISPLAYS_LIVE_TEST') == '1', 'Use the isolated check-dynamic.py test unless intentionally testing the live desktop'
assert not (Path(os.environ['XDG_RUNTIME_DIR']) / 'teamviewer-virtual-monitor.json').exists(), 'A virtual-monitor snapshot is already active'
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

def state():
    data = bus.call_sync('org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
        'org.gnome.Mutter.DisplayConfig', 'GetCurrentState', None, None, 0, 3000, None).unpack()
    layout = [(item[0:5], [spec[0] for spec in item[5]]) for item in data[2]]
    active = {spec[0] for item in data[2] for spec in item[5]}
    primary = next(spec[0] for item in data[2] if item[4] for spec in item[5])
    modes = {spec[0]: [(mode[1], mode[2]) for mode in choices if mode[6].get('is-current')]
        for spec, choices, properties in data[1]}
    return active, primary, modes, layout

def wait(check):
    current = None
    for attempt in range(150):
        current = state()
        if check(current): return current
        time.sleep(.05)
    raise AssertionError(f'Timed out: {current}')

baseline = state()
assert len(baseline[0]) == 2 and all(not name.startswith('Meta-') for name in baseline[0]), 'Two physical displays are required'
primary = baseline[1]
secondary = next(iter(baseline[0] - {primary}))
for selection in ['', primary, secondary]:
    env = dict(os.environ, TEAMVIEWER_2K_REPLACE_MONITOR=selection)
    process = subprocess.Popen(['python3', str(root / 'extension/helpers/virtual-monitor.py')],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        replaced = selection or primary
        kept = next(iter(baseline[0] - {replaced}))
        current = wait(lambda data: len(data[0]) == 2 and replaced not in data[0] and
            data[1] not in baseline[0] and data[2][data[1]] == [(2560, 1440)])
        assert kept in current[0] and current[2][kept] == baseline[2][kept]
    finally:
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired: process.kill();process.wait()
        if process.returncode != 0: print(process.communicate())
        subprocess.run(['python3', str(root / 'extension/helpers/virtual-monitor.py'), '--restore'], check=True)
        wait(lambda data: data == baseline)
    assert process.returncode == 0, process.returncode
    print(f'PASS: replace {selection or "current primary"}, keep the other display, restore the original layout and primary', flush=True)
