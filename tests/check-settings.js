import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const root = Gio.File.new_for_uri(import.meta.url).get_parent().get_parent().get_path();
const source = Gio.SettingsSchemaSource.new_from_directory(`${root}/extension/schemas`,
    Gio.SettingsSchemaSource.get_default(), false);
const settings = new Gio.Settings({settings_schema: source.lookup('org.gnome.shell.extensions.teamviewer-2k', false),
    backend: Gio.memory_settings_backend_new()});
function assert(condition, message) { if (!condition) throw new Error(message); }
assert(settings.get_strv('restore-displays')[0] === '<Super><Shift>F12', 'Default force-off shortcut must be available');
assert(!settings.settings_schema.has_key('automatic'), 'Automatic must be absent');
assert(JSON.parse(settings.get_string('virtual-displays'))[0].width === 2560, 'Preserve the default display');
assert(!settings.settings_schema.has_key('gnome-remote-access'), 'Remote automation must be removed');
assert(settings.get_string('replacement-monitor') === '', 'Default must follow the physical primary');
settings.set_string('replacement-monitor', 'HDMI-1');
assert(settings.get_string('replacement-monitor') === 'HDMI-1', 'Explicit connector selection must persist');
settings.reset('replacement-monitor');
assert(settings.get_string('replacement-monitor') === '', 'Reset must return to primary selection');
print('PASS: settings defaults, physical connector selection, and reset');
