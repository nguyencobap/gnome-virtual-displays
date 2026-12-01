import Gio from 'gi://Gio';
import Adw from 'gi://Adw';
import Gtk from 'gi://Gtk';
import GLib from 'gi://GLib';

const directory = ARGV[0];
Gio.resources_register(Gio.Resource.load('/usr/share/gnome-shell/org.gnome.Shell.Extensions.src.gresource'));
const {default: Preferences} = await import(`file://${directory}/prefs.js`);
const [, bytes] = Gio.File.new_for_path(`${directory}/metadata.json`).load_contents(null);
const metadata = JSON.parse(new TextDecoder().decode(bytes));
const prefs = new Preferences({...metadata, path: directory, dir: Gio.File.new_for_path(directory)});
const settings = prefs.getSettings();
const findProgram = GLib.find_program_in_path;
if (GLib.getenv('TEST_MISSING_PYTHON') === '1')
    GLib.find_program_in_path = program => program === '/usr/bin/python3' ? null : findProgram(program);
const app = new Adw.Application({application_id: 'org.local.TeamViewer2K.PreferencesTest',
    flags: Gio.ApplicationFlags.NON_UNIQUE});
let window;
function descendants(widget) {
    const widgets = [widget];
    for (let child = widget.get_first_child(); child; child = child.get_next_sibling())
        widgets.push(...descendants(child));
    return widgets;
}
function rows() {
    return descendants(window).filter(widget => widget instanceof Adw.ExpanderRow);
}
function button(tooltip) {
    return descendants(window).find(widget => widget instanceof Gtk.Button && widget.tooltip_text === tooltip);
}
app.connect('activate', () => {
    window = new Adw.PreferencesWindow({application: app, title: 'Virtual Displays'});
    prefs.fillPreferencesWindow(window);
    window.present();
});
const xml = `<node><interface name="org.local.TeamViewer2K.PreferencesTest">
<method name="Snapshot"><arg type="s" direction="out"/></method>
<method name="Add"/><method name="Remove"><arg type="u" direction="in"/></method>
<method name="Resolution"><arg type="u" direction="in"/><arg type="u" direction="in"/><arg type="u" direction="in"/></method>
<method name="Replace"><arg type="u" direction="in"/><arg type="s" direction="in"/></method>
<method name="Primary"><arg type="u" direction="in"/></method><method name="Save"/><method name="Reset"/>
<method name="SetShortcut"><arg type="s" direction="in"/></method><method name="ResetShortcut"/>
<method name="Retry"/>
</interface></node>`;
const exported = Gio.DBusExportedObject.wrapJSObject(xml, {
    Snapshot() {
        const widgets = window ? descendants(window) : [];
        return JSON.stringify({profiles: JSON.parse(settings.get_string('virtual-displays')),
            rows: window ? rows().map(row => ({title: row.title, subtitle: row.subtitle})) : [],
            status: widgets.find(widget => widget instanceof Adw.ActionRow && widget.title === 'Configuration')?.subtitle,
            shortcut: settings.get_strv('restore-displays'),
            mapped: window?.get_mapped() ?? false,
            requirementDescriptions: widgets.filter(widget => widget instanceof Adw.PreferencesGroup).map(widget => widget.description),
            requirementTitles: widgets.filter(widget => widget instanceof Adw.PreferencesGroup).map(widget => widget.title),
            issueTitles: widgets.filter(widget => widget instanceof Adw.ActionRow).map(widget => widget.title),
            commands: widgets.filter(widget => widget instanceof Gtk.Label && widget.has_css_class('monospace')).map(widget => widget.label),
            hasAutomatic: widgets.some(widget => widget instanceof Adw.SwitchRow && widget.title === 'Automatic')});
    },
    Add() { button('Add virtual display').emit('clicked'); },
    Remove(index) {
        descendants(rows()[index]).find(widget => widget instanceof Gtk.Button && widget.tooltip_text === 'Remove virtual display').emit('clicked');
    },
    Resolution(index, width, height) {
        const widgets = descendants(rows()[index]);
        widgets.find(widget => widget instanceof Adw.SpinRow && widget.title === 'Width (pixels)').value = width;
        widgets.find(widget => widget instanceof Adw.SpinRow && widget.title === 'Height (pixels)').value = height;
    },
    Replace(index, target) {
        const combo = descendants(rows()[index]).find(widget => widget instanceof Adw.ComboRow);
        const label = target === '' ? 'Add alongside physical displays' : target === '@primary' ? 'Current primary display' : target;
        const i = Array.from({length: combo.model.get_n_items()}, (_, n) => n)
            .find(n => combo.model.get_string(n).startsWith(label));
        if (i === undefined) throw new Error(`Unknown replacement: ${target}`);
        combo.selected = i;
    },
    Primary(index) {
        descendants(window).find(widget => widget instanceof Adw.ComboRow && widget.title === 'Primary display').selected = index;
    },
    Save() { descendants(window).find(widget => widget instanceof Gtk.Button && widget.label === 'Save').emit('clicked'); },
    Reset() { button('Reset virtual displays').emit('clicked'); },
    SetShortcut(value) { settings.set_strv('restore-displays', [value]); },
    ResetShortcut() { settings.reset('restore-displays'); },
    Retry() {
        GLib.find_program_in_path = findProgram;
        descendants(window).find(widget => widget instanceof Gtk.Button && widget.label === 'Check again').emit('clicked');
    },

});
exported.export(Gio.DBus.session, '/org/local/TeamViewer2K/PreferencesTest');
Gio.bus_own_name_on_connection(Gio.DBus.session, 'org.local.TeamViewer2K.PreferencesTest', Gio.BusNameOwnerFlags.NONE, null, null);
await app.runAsync([]);
