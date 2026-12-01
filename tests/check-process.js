import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {setEnabled} from '../extension/process.js';

const directory = GLib.dir_make_tmp('virtual-displays-process-test-XXXXXX');
GLib.mkdir_with_parents(`${directory}/helpers`, 0o700);
GLib.file_set_contents(`${directory}/helpers/virtual-monitor.py`, `import json,os,pathlib,sys
root=pathlib.Path(__file__).parent
if '--restore' in sys.argv:
    root.joinpath('restored').write_text('yes')
else:
    root.joinpath('pid').write_text(str(os.getpid()))
    root.joinpath('config').write_text(os.environ.get('VIRTUAL_DISPLAYS_CONFIG',''))
    print(json.dumps({'state':'on'}),flush=True)
    sys.stdin.read()
`);
let state;
const states = [];
function changed(value) { state = value; states.push(value); }
async function wait(check) {
    for (let attempt = 0; attempt < 150; attempt++) {
        if (check()) return;
        await new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 20, () => {
            resolve(); return GLib.SOURCE_REMOVE;
        }));
    }
    throw new Error(`Timed out: ${JSON.stringify(states)}`);
}
function assert(condition, message) { if (!condition) throw new Error(message); }
function read(name) { return new TextDecoder().decode(GLib.file_get_contents(`${directory}/helpers/${name}`)[1]); }
try {
    await setEnabled(directory, false, changed);
    assert(state === 'off' && !GLib.file_test(`${directory}/helpers/pid`, GLib.FileTest.EXISTS), 'Default off must not launch a worker');
    const configuration = JSON.stringify([{width:1600,height:900,replace:'',primary:false}]);
    await setEnabled(directory, true, changed, configuration);
    await wait(() => state === 'on');
    const pid = Number(read('pid'));
    assert(read('config') === configuration, 'Display profiles must reach the helper');
    await Promise.all([setEnabled(directory, true, changed), setEnabled(directory, false, changed)]);
    assert(state === 'off', 'Queued disable must win');
    assert(!GLib.file_test(`/proc/${pid}`, GLib.FileTest.EXISTS), 'Old helper must exit');
    assert(read('restored') === 'yes', 'Stop must restore displays');
    await setEnabled(directory, true, changed);
    await wait(() => state === 'on');
    const victim = Number(read('pid'));
    GLib.unlink(`${directory}/helpers/restored`);
    const kill = Gio.Subprocess.new(['/usr/bin/kill','-KILL',`${victim}`],Gio.SubprocessFlags.NONE);
    kill.wait_check(null);
    await wait(() => state === 'error');
    assert(read('restored') === 'yes', 'Crash must restore layout before reporting an error');
    await setEnabled(directory, false, changed);
    assert(state === 'off', 'Cleanup after crash must succeed');
    print('PASS: manual helper start/stop, default off, profile transport, queued disable, crash restoration and recovery');
} finally {
    await setEnabled(directory, false, changed);
    for (const name of ['virtual-monitor.py','pid','config','restored']) GLib.unlink(`${directory}/helpers/${name}`);
    GLib.rmdir(`${directory}/helpers`);GLib.rmdir(directory);
}
