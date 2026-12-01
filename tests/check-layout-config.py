#!/usr/bin/python3
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extension/helpers'))
from layout import build_layout, monitor_config, parse_displays, replacement_targets


def profile(width=2560, height=1440, replace='', primary=False):
    return dict(width=width, height=height, replace=replace, primary=primary)


def monitor(connector, width, height):
    return [(connector, 'test', '', ''), [('mode', width, height, 60.0, 1.0, [1.0], {'is-current': True})], {}]


state = [1, [monitor('DP-1', 1920, 1080), monitor('HDMI-1', 1920, 1080)],
         [(0, 0, 1.0, 0, True, [('DP-1', '', '', '')], {}),
          (1920, 0, 1.0, 0, False, [('HDMI-1', '', '', '')], {})], {}]
original = monitor_config(state)


def configure(displays):
    current = copy.deepcopy(state)
    connectors = []
    for i, display in enumerate(displays):
        connector = f'Meta-{i}'
        connectors.append(connector)
        current[1].append(monitor(connector, display['width'], display['height']))
        current[2].append((0, 0, 1.0, 0, False, [(connector, '', '', '')], {}))
    return build_layout(original, current, parse_displays(json.dumps(displays)), connectors)


result = configure([profile(replace='@primary', primary=True)])
assert [spec[0] for item in result for spec in item[5]] == ['Meta-0', 'HDMI-1']
assert result[0][4] and result[1][0] == 2560
result = configure([profile(1280, 720, '@primary', True)])
assert result[1][0] == 1280, 'A smaller replacement must not leave a disconnected gap'
result = configure([profile(1280, 720, 'HDMI-1')])
assert result[0] == original[0], 'Replacing secondary must keep the primary monitor'
assert result[1][0] == 1920 and not result[1][4]
result = configure([profile(1600, 900), profile(1024, 768), profile(1920, 1080)])
assert result[:2] == original and len(result) == 5, 'Append must preserve all physical displays'
assert sum(item[4] for item in result) == 1
result = configure([profile(1920, 1080, 'DP-1'), profile(1280, 720, 'HDMI-1', True), profile(800, 600)])
assert len(result) == 3 and next(item for item in result if item[4])[5][0][0] == 'Meta-1'
assert len(configure([profile(640, 480) for _ in range(70)])) == 72, 'No fixed number-of-displays cap'
for invalid in ['{}', '[null]', json.dumps([profile(width=True)]), json.dumps([profile(height=0)]),
                json.dumps([profile(width=16385)]), json.dumps([profile(primary=True), profile(primary=True)]),
                json.dumps([profile(replace='DP-1'), profile(replace='DP-1')])]:
    try:
        parse_displays(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError(f'Accepted invalid configuration: {invalid}')
for profiles in [[profile(replace='missing')], [profile(replace='@primary'), profile(replace='DP-1')]]:
    try:
        replacement_targets(original, profiles)
    except ValueError:
        pass
    else:
        raise AssertionError('Unavailable or duplicate resolved replacement must fail before changing displays')
print('PASS: custom resolutions, append, replace one/both, primary selection, 70 displays and invalid configuration rejection')
