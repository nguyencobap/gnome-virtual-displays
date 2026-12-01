import Gio from 'gi://Gio';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {state as testState} from './test-process.js';
let testKeyboard = null;
let testInstance = null;
let preferencesRequested = 0;
const destroyedWidgets = {icon: 0, status: 0, toggle: 0, preferences: 0};
const originalEnable = VirtualDisplaysExtension.prototype.enable;
VirtualDisplaysExtension.prototype.enable = function () {
    testInstance = this;
    originalEnable.call(this);
    for (const name of Object.keys(destroyedWidgets))
        this[`_${name}`].connect('destroy', () => destroyedWidgets[name]++);
};
VirtualDisplaysExtension.prototype.openPreferences = () => preferencesRequested++;
const xml = `<node><interface name="org.local.TeamViewer2K.Test">
<method name="Snapshot"><arg type="s" direction="out"/></method>
<method name="Toggle"/><method name="Settings"/>
<method name="Disable"/><method name="Enable"/><method name="FailNext"/>
<method name="Lock"/><method name="Unlock"/>
<method name="PressKeys"><arg type="au" direction="in"/></method>
<method name="Capture"><arg type="s" direction="in"/></method>
</interface></node>`;
VirtualDisplaysExtension.testExport = Gio.DBusExportedObject.wrapJSObject(xml, {
    Snapshot() {
        return JSON.stringify({active: testInstance?._active, state: testInstance?._state, startingUp: Main.layoutManager._startingUp,
            status: testInstance?._status?.label.text, switchOn: testInstance?._toggle?.state, hasToggle: Boolean(testInstance?._toggle),
            shortcut: testInstance?._settings?.get_strv('restore-displays'),
            binding: testInstance?._bindingRegistered,
            destroyedWidgets,
            signalsCleared: testInstance?._sessionId === null && testInstance?._toggleId === null && testInstance?._preferencesId === null,
            controlsSensitive: testInstance?._active ? testInstance._toggle.reactive && testInstance._preferences.reactive : false,
            icon: testInstance?._icon?.icon_name, controller: testState.controller,
            requested: testState.requested, preferencesRequested,
            panelRemoved: testInstance?._button === null});
    },
    Toggle() { testInstance._toggle.toggle(); },
    PressKeys(keys) {
        testKeyboard ??= (global.stage.context?.get_backend() ?? Clutter.get_default_backend())
            .get_default_seat().create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        GLib.idle_add(GLib.PRIORITY_LOW, () => {
            const time = GLib.get_monotonic_time();
            for (const key of keys) testKeyboard.notify_keyval(time, key, Clutter.KeyState.PRESSED);
            for (const key of [...keys].reverse()) testKeyboard.notify_keyval(time + 1, key, Clutter.KeyState.RELEASED);
            return GLib.SOURCE_REMOVE;
        });
    },
    Settings() { testInstance._preferences.emit('activate', null); },
    Disable() { Main.extensionManager.disableExtension('teamviewer-2k@nguyencobap.github.io'); },
    Enable() { Main.extensionManager.enableExtension('teamviewer-2k@nguyencobap.github.io'); },
    FailNext() { testState.fail = true; },
    Lock() { Main.sessionMode.pushMode('unlock-dialog'); },
    Unlock() { Main.sessionMode.popMode('unlock-dialog'); },
    async CaptureAsync([path], invocation) {
        try {
            Main.overview.hide();
            const window = global.get_window_actors().map(actor => actor.meta_window)
                .find(window => window.title === 'Virtual Displays');
            window?.activate(global.get_current_time());
            await new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 300, () => {
                resolve(); return GLib.SOURCE_REMOVE;
            }));
            const stream = Gio.File.new_for_path(path).replace(null, false, Gio.FileCreateFlags.REPLACE_DESTINATION, null);
            await new Shell.Screenshot().screenshot(false, stream);
            stream.close(null);
            invocation.return_value(null);
        } catch (error) {
            invocation.return_dbus_error('org.local.TeamViewer2K.CaptureError', String(error));
        }
    },
});
VirtualDisplaysExtension.testExport.export(Gio.DBus.session, '/org/local/TeamViewer2K/Test');
Gio.bus_own_name_on_connection(Gio.DBus.session, 'org.local.TeamViewer2K.Test', Gio.BusNameOwnerFlags.NONE, null, null);
