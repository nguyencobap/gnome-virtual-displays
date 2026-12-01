// SPDX-License-Identifier: GPL-3.0-or-later
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';
import Gdk from 'gi://Gdk';
import GLib from 'gi://GLib';

import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

Gio._promisify(Gio.DBusConnection.prototype, 'call', 'call_finish');
Gio._promisify(Gio.Subprocess.prototype, 'communicate_utf8_async', 'communicate_utf8_finish');

export default class VirtualDisplaysPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        window.set_default_size(660, 540);
        const page = new Adw.PreferencesPage({title: 'Requirements', icon_name: 'dialog-warning-symbolic'});
        const status = new Adw.PreferencesGroup({title: 'Checking requirements'});
        const retry = new Gtk.Button({label: 'Check again', valign: Gtk.Align.CENTER});
        status.set_header_suffix(retry);
        page.add(status);
        window.add(page);
        let groups = [];
        let process = null;
        let closed = false;
        const cancellable = new Gio.Cancellable();
        window.connect('close-request', () => {
            closed = true;
            cancellable.cancel();
            process?.force_exit();
            return false;
        });
        const check = async () => {
            retry.sensitive = false;
            status.title = 'Checking requirements…';
            status.description = 'Checking Python, GStreamer and PipeWire.';
            for (const group of groups)
                page.remove(group);
            groups = [];
            let timer = 0;
            let timedOut = false;
            try {
                let report;
                if (!GLib.find_program_in_path('/usr/bin/python3')) {
                    const identities = [GLib.get_os_info('ID'), ...(GLib.get_os_info('ID_LIKE') ?? '').split(' ')];
                    const command = identities.some(id => ['ubuntu', 'debian'].includes(id)) ? 'sudo apt update && sudo apt install python3' :
                        identities.includes('fedora') ? 'sudo dnf install python3' :
                            identities.includes('arch') ? 'sudo pacman -S --needed python' : '';
                    report = {issues: [{title: 'System Python 3', detail: 'Install /usr/bin/python3, then check again to verify the remaining dependencies.'}],
                        commands: command ? [{title: 'Install Python', command}] : [], distribution: GLib.get_os_info('PRETTY_NAME') ?? 'this distribution'};
                } else {
                    process = Gio.Subprocess.new(['/usr/bin/python3', `${this.path}/helpers/check-dependencies.py`],
                        Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
                    timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 10000, () => {
                        timer = 0;
                        timedOut = true;
                        process?.force_exit();
                        return GLib.SOURCE_REMOVE;
                    });
                    const [stdout, stderr] = await process.communicate_utf8_async(null, cancellable);
                    if (closed)
                        return;
                    if (timedOut)
                        throw new Error('Dependency check timed out. Try again.');
                    if (!process.get_successful())
                        throw new Error(stderr.trim().slice(0, 500) || 'The dependency checker could not run. Reinstall Virtual Displays and try again.');
                    report = JSON.parse(stdout);
                }
                if (closed)
                    return;
                if (report.issues.length === 0) {
                    window.remove(page);
                    this._fillSettingsWindow(window);
                    return;
                }
                status.title = 'Requirements not met';
                status.description = 'Install or start the components below, then check again. Your display settings are preserved.';
                const missing = new Adw.PreferencesGroup({title: 'Missing or unavailable components'});
                for (const issue of report.issues) {
                    const row = new Adw.ActionRow({title: issue.title, subtitle: issue.detail, use_markup: false});
                    row.add_prefix(new Gtk.Image({icon_name: 'dialog-warning-symbolic'}));
                    missing.add(row);
                }
                groups.push(missing);
                page.add(missing);
                const instructions = new Adw.PreferencesGroup({title: 'How to fix',
                    description: report.commands.length ? `Commands for ${report.distribution}. Run them in a terminal, then select Check again.` :
                        'Install the listed components using your distribution’s package manager, then select Check again.'});
                for (const entry of report.commands) {
                    const box = new Gtk.Box({orientation: Gtk.Orientation.HORIZONTAL, spacing: 12,
                        margin_top: 12, margin_bottom: 12, margin_start: 12, margin_end: 12});
                    box.append(new Gtk.Label({label: `${entry.title}\n${entry.command}`, selectable: true,
                        wrap: true, xalign: 0, hexpand: true, css_classes: ['monospace']}));
                    const copy = new Gtk.Button({icon_name: 'edit-copy-symbolic', tooltip_text: 'Copy command', valign: Gtk.Align.CENTER});
                    copy.connect('clicked', () => window.get_clipboard().set(entry.command));
                    box.append(copy);
                    instructions.add(box);
                }
                groups.push(instructions);
                page.add(instructions);
            } catch (error) {
                if (!closed) {
                    status.title = 'Dependency check failed';
                    status.description = error.message;
                }
            } finally {
                if (timer)
                    GLib.source_remove(timer);
                process = null;
                if (!closed)
                    retry.sensitive = true;
            }
        };
        retry.connect('clicked', check);
        check();
    }

    _fillSettingsWindow(window) {
        const settings = this.getSettings();
        const page = new Adw.PreferencesPage({title: 'Displays', icon_name: 'video-display-symbolic'});
        const group = new Adw.PreferencesGroup({title: 'Virtual displays',
            description: 'Add displays or replace physical displays. Saved changes apply the next time virtual displays are enabled.'});
        const add = new Gtk.Button({icon_name: 'list-add-symbolic', tooltip_text: 'Add virtual display',
            valign: Gtk.Align.CENTER});
        group.set_header_suffix(add);
        const primary = new Adw.ComboRow({title: 'Primary display'});
        group.add(primary);
        page.add(group);
        const configuration = new Adw.PreferencesGroup();
        const saveRow = new Adw.ActionRow({title: 'Configuration', subtitle: 'Saved'});
        const save = new Gtk.Button({label: 'Save', valign: Gtk.Align.CENTER});
        const reset = new Gtk.Button({icon_name: 'edit-undo-symbolic', tooltip_text: 'Reset virtual displays',
            valign: Gtk.Align.CENTER});
        saveRow.add_suffix(reset);
        saveRow.add_suffix(save);
        configuration.add(saveRow);
        page.add(configuration);
        const shortcuts = new Adw.PreferencesGroup({title: 'Force off',
            description: 'Restore physical displays for the current connection. Virtual displays remain off until you enable them again.'});
        const shortcut = new Adw.ActionRow({title: 'Restore physical displays'});
        const shortcutLabel = new Gtk.ShortcutLabel({accelerator: settings.get_strv('restore-displays')[0] ?? ''});
        const changeShortcut = new Gtk.Button({child: shortcutLabel, valign: Gtk.Align.CENTER,
            tooltip_text: 'Change shortcut'});
        changeShortcut.connect('clicked', () => this._captureShortcut(window, settings));
        const resetShortcut = new Gtk.Button({icon_name: 'edit-undo-symbolic', valign: Gtk.Align.CENTER,
            tooltip_text: 'Reset shortcut'});
        resetShortcut.connect('clicked', () => settings.reset('restore-displays'));
        shortcut.add_suffix(changeShortcut);
        shortcut.add_suffix(resetShortcut);
        shortcut.activatable_widget = changeShortcut;
        shortcuts.add(shortcut);
        page.add(shortcuts);
        window.add(page);
        window.set_default_size(660, 680);
        let closed = false;
        let rows = [];
        let syncing = false;
        let connectors = ['', '@primary'];
        let labels = ['Add alongside physical displays', 'Current primary display'];
        let physicalPrimary = '';
        let displays;
        try {
            displays = JSON.parse(settings.get_string('virtual-displays'));
            if (!Array.isArray(displays) || !displays.every(display => display &&
                ['width', 'height'].every(key => Number.isInteger(display[key]) && display[key] >= 1 && display[key] <= 16384) &&
                typeof display.replace === 'string' && typeof display.primary === 'boolean') ||
                displays.filter(display => display.primary).length > 1)
                throw new Error('Invalid display fields');
            if (!settings.get_user_value('virtual-displays'))
                displays[0].replace = settings.get_string('replacement-monitor') || '@primary';
        } catch (error) {
            displays = [];
            saveRow.subtitle = `Invalid saved configuration: ${error.message}. Reset to start again.`;
        }
        const summary = display => `${display.width} × ${display.height} · ${
            labels[connectors.indexOf(display.replace)] ?? display.replace}${display.primary ? ' · Primary' : ''}`;
        const dirty = () => {
            saveRow.subtitle = 'Unsaved changes';
            save.sensitive = true;
        };
        const render = () => {
            syncing = true;
            for (const row of rows)
                group.remove(row);
            rows = [];
            primary.model = Gtk.StringList.new(['Keep physical primary when available',
                ...displays.map((_display, i) => `Virtual display ${i + 1}`)]);
            primary.selected = displays.findIndex(display => display.primary) + 1;
            for (const [index, display] of displays.entries()) {
                const row = new Adw.ExpanderRow({title: `Virtual display ${index + 1}`,
                    subtitle: summary(display), expanded: displays.length === 1});
                const remove = new Gtk.Button({icon_name: 'user-trash-symbolic', valign: Gtk.Align.CENTER,
                    tooltip_text: 'Remove virtual display'});
                row.add_suffix(remove);
                remove.connect('clicked', () => {
                    displays.splice(index, 1);
                    dirty();
                    render();
                });
                for (const dimension of ['width', 'height']) {
                    const spin = Adw.SpinRow.new_with_range(1, 16384, 1);
                    spin.title = dimension === 'width' ? 'Width (pixels)' : 'Height (pixels)';
                    spin.value = display[dimension];
                    spin.connect('notify::value', () => {
                        display[dimension] = Math.round(spin.value);
                        row.subtitle = summary(display);
                        dirty();
                    });
                    row.add_row(spin);
                }
                const choices = [...connectors];
                const names = [...labels];
                if (!choices.includes(display.replace)) {
                    choices.push(display.replace);
                    names.push(`${display.replace} — not connected`);
                }
                const replace = new Adw.ComboRow({title: 'Replace', model: Gtk.StringList.new(names),
                    selected: choices.indexOf(display.replace)});
                replace.connect('notify::selected', () => {
                    display.replace = choices[replace.selected];
                    row.subtitle = summary(display);
                    dirty();
                });
                row.add_row(replace);
                rows.push(row);
                group.add(row);
            }
            syncing = false;
        };
        primary.connect('notify::selected', () => {
            if (syncing)
                return;
            displays.forEach((display, i) => {
                display.primary = i + 1 === primary.selected;
                rows[i].subtitle = summary(display);
            });
            dirty();
        });
        add.connect('clicked', () => {
            displays.push({width: 2560, height: 1440, replace: '', primary: false});
            dirty();
            render();
            rows.at(-1).expanded = true;
        });
        reset.connect('clicked', () => {
            displays = [{width: 2560, height: 1440, replace: '@primary', primary: true}];
            dirty();
            render();
        });
        save.connect('clicked', () => {
            const targets = displays.map(display => display.replace === '@primary' ? physicalPrimary || '@primary' : display.replace)
                .filter(Boolean);
            if (new Set(targets).size !== targets.length) {
                saveRow.subtitle = 'Choose each physical display at most once.';
                return;
            }
            settings.set_string('virtual-displays', JSON.stringify(displays));
            saveRow.subtitle = 'Saved · Applies on the next activation';
            save.sensitive = false;
        });
        save.sensitive = false;
        const shortcutChanged = settings.connect('changed::restore-displays', () =>
            shortcutLabel.set_accelerator(settings.get_strv('restore-displays')[0] ?? ''));
        window.connect('close-request', () => {
            closed = true;
            settings.disconnect(shortcutChanged);
            return false;
        });
        render();
        Gio.DBus.session.call('org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig', 'GetCurrentState', null, null,
            Gio.DBusCallFlags.NONE, 5000, null).then(reply => {
            if (closed)
                return;
            const [, monitors, logical] = reply.deepUnpack();
            physicalPrimary = logical.find(item => item[4])?.[5]?.[0]?.[0] ?? '';
            for (const [spec, , properties] of monitors) {
                if (spec[0].startsWith('Meta-'))
                    continue;
                connectors.push(spec[0]);
                labels.push(`${properties['display-name']?.deepUnpack() ?? spec[1]} — ${spec[0]}`);
            }
            render();
        }).catch(error => {
            if (!closed)
                group.description = `Physical displays unavailable: ${error.message}`;
        });
    }

    _captureShortcut(window, settings) {
        const dialog = new Adw.AlertDialog({heading: 'Set shortcut',
            body: 'Press a shortcut with Ctrl, Alt or Super, or a function key. Esc cancels.',
            close_response: 'cancel', default_response: 'cancel'});
        dialog.add_response('cancel', 'Cancel');
        const controller = new Gtk.EventControllerKey({propagation_phase: Gtk.PropagationPhase.CAPTURE,
            propagation_limit: Gtk.PropagationLimit.NONE});
        controller.connect('key-pressed', (keys, keyval, _keycode, state) => {
            if (keyval === Gdk.KEY_Escape) {
                dialog.close();
                return Gdk.EVENT_STOP;
            }
            if (keys.get_current_event()?.is_modifier())
                return Gdk.EVENT_STOP;
            const modifiers = state & Gtk.accelerator_get_default_mod_mask();
            const commandModifiers = modifiers & (Gdk.ModifierType.CONTROL_MASK |
                Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK |
                Gdk.ModifierType.META_MASK | Gdk.ModifierType.HYPER_MASK);
            if (!commandModifiers && [Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space].includes(keyval)) {
                dialog.close();
                return Gdk.EVENT_STOP;
            }
            if (!commandModifiers && keyval === Gdk.KEY_Tab)
                return Gdk.EVENT_PROPAGATE;
            const key = Gdk.keyval_to_lower(keyval);
            const functionKey = key >= Gdk.KEY_F1 && key <= Gdk.KEY_F35;
            if (!Gtk.accelerator_valid(key, modifiers) || (!commandModifiers && !functionKey)) {
                dialog.body = 'Use Ctrl, Alt or Super with another key, or a function key. Esc cancels.';
                return Gdk.EVENT_STOP;
            }
            settings.set_strv('restore-displays', [Gtk.accelerator_name(key, modifiers)]);
            dialog.close();
            return Gdk.EVENT_STOP;
        });
        window.add_controller(controller);
        const surface = window.get_surface();
        surface.inhibit_system_shortcuts(null);
        dialog.connect('closed', () => {
            if (!surface.is_destroyed()) {
                window.remove_controller(controller);
                surface.restore_system_shortcuts();
            }
        });
        dialog.present(window);
    }
}
