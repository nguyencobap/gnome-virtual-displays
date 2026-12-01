// SPDX-License-Identifier: GPL-3.0-or-later
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

Gio._promisify(Gio.Subprocess.prototype, 'wait_async', 'wait_finish');
Gio._promisify(Gio.DataInputStream.prototype, 'read_line_async', 'read_line_finish_utf8');
let pending = Promise.resolve();
let current = null;
async function output(process, changed) {
    const reader = new Gio.DataInputStream({base_stream: process.get_stdout_pipe()});
    try {
        while (true) {
            const [line] = await reader.read_line_async(GLib.PRIORITY_DEFAULT, null);
            if (line === null)
                break;
            try {
                const message = JSON.parse(line);
                if (current === process && ['on', 'error'].includes(message.state))
                    changed(message.state);
            } catch {
                console.log(`Virtual Displays: ${line}`);
            }
        }
    } catch (error) {
        if (current === process)
            console.error(error);
    } finally {
        reader.close(null);
    }
}

async function stop(directory) {
    const process = current;
    current = null;
    if (process) {
        process.get_stdin_pipe().close(null);
        let timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 25000, () => {
            timer = 0;
            process.force_exit();
            return GLib.SOURCE_REMOVE;
        });
        try {
            await process.wait_async(null);
        } finally {
            if (timer)
                GLib.source_remove(timer);
        }
    }
    const restore = Gio.Subprocess.new(['/usr/bin/python3', `${directory}/helpers/virtual-monitor.py`, '--restore'],
        Gio.SubprocessFlags.NONE);
    await restore.wait_async(null);
    if (!restore.get_successful())
        throw new Error('Could not restore the physical display layout');
}

export function setEnabled(directory, enabled, changed, configuration = null) {
    pending = pending.catch(() => {}).then(async () => {
        await stop(directory);
        if (!enabled) {
            changed('off');
            return;
        }
        const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE});
        if (configuration !== null)
            launcher.setenv('VIRTUAL_DISPLAYS_CONFIG', configuration, true);
        const process = launcher.spawnv(['/usr/bin/python3', `${directory}/helpers/virtual-monitor.py`, '--parent-pipe']);
        current = process;
        const drained = output(process, changed);
        process.wait_async(null).then(async () => {
            await drained;
            pending = pending.catch(() => {}).then(async () => {
                if (current !== process)
                    return;
                try {
                    await stop(directory);
                } finally {
                    changed('error');
                }
            });
            pending.catch(error => console.error(error));
        }).catch(error => console.error(error));
    });
    return pending;
}
