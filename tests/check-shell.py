#!/usr/bin/python3
"""Run under a private dbus-run-session; real Shell UI with a fake service backend."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import gi
gi.require_version("Gdk", "4.0")
from gi.repository import Gio, GLib, Gdk

root = Path(__file__).resolve().parents[1]
uuid = "teamviewer-2k@nguyencobap.github.io"
with tempfile.TemporaryDirectory(prefix="teamviewer-2k-shell-") as temporary:
    temporary = Path(temporary)
    for key, subdir in [("XDG_RUNTIME_DIR", "runtime"), ("XDG_DATA_HOME", "data"),
                        ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache")]:
        directory = temporary / subdir
        directory.mkdir(mode=0o700)
        os.environ[key] = str(directory)
    os.environ.update(GSETTINGS_BACKEND="keyfile", LIBGL_ALWAYS_SOFTWARE="1")
    extension = temporary / "data/gnome-shell/extensions" / uuid
    shutil.copytree(root / "extension", extension)
    code = (extension / "extension.js").read_text().replace(
        "Main.notifyError('Virtual Displays', error.message);", "global._virtualDisplaysTestError = error.message;")
    (extension / "extension.js").write_text(code)
    shutil.copy2(root / "tests/fake-process.js", extension / "process.js")
    shutil.copy2(root / "tests/fake-process.js", extension / "test-process.js")
    # Both imports must refer to the same fake state.
    (extension / "process.js").write_text("export * from './test-process.js';\n")
    with (extension / "extension.js").open("a") as file:
        file.write("\n" + (root / "tests/shell-harness.js").read_text())
    subprocess.run(["glib-compile-schemas", "--strict", str(extension / "schemas")], check=True)
    subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "false"], check=True)
    subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", f"['{uuid}']"], check=True)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def call(name, path, interface, method, args=None):
        return bus.call_sync(name, path, interface, method, args, None, 0, 3000, None).unpack()

    def action(method, args=None):
        return call("org.local.TeamViewer2K.Test", "/org/local/TeamViewer2K/Test",
                    "org.local.TeamViewer2K.Test", method, args)

    def snapshot():
        return json.loads(action("Snapshot")[0])

    def wait(check, getter=snapshot):
        last = None
        for attempt in range(200):
            assert shell.poll() is None, "Isolated GNOME Shell exited"
            try:
                last = getter()
                if check(last):
                    return last
            except GLib.Error:
                pass
            time.sleep(.05)
        raise AssertionError(f"Timed out: {last}")

    log = (temporary / "shell.log").open("w+")
    pipewire = subprocess.Popen(["pipewire"], stdout=log, stderr=log)
    shell = subprocess.Popen(["gnome-shell", "--headless", "--no-x11",
                              "--wayland-display=teamviewer-2k-test", "--virtual-monitor=1280x720"],
                             stdout=log, stderr=log)
    prefs = None
    try:
        current = wait(lambda s: s["active"] and s["state"] == "off" and not s["startingUp"])
        assert current["hasToggle"] and not current["switchOn"] and current["controller"] == "inactive"
        assert current["binding"] and current["shortcut"] == ["<Super><Shift>F12"]
        first, = call("org.gnome.Mutter.RemoteDesktop", "/org/gnome/Mutter/RemoteDesktop",
                      "org.gnome.Mutter.RemoteDesktop", "CreateSession")
        call("org.gnome.Mutter.RemoteDesktop", first, "org.gnome.Mutter.RemoteDesktop.Session", "Start")
        assert snapshot()["state"] == "off", "Remote sessions must not enable displays"
        action("Toggle")
        current = wait(lambda s: s["state"] == "on")
        assert current["switchOn"] and current["icon"] == "display-projector-symbolic"
        call("org.gnome.Mutter.RemoteDesktop", first, "org.gnome.Mutter.RemoteDesktop.Session", "Stop")
        assert snapshot()["state"] == "on", "Disconnect must not change manual state"
        action("Lock")
        current = wait(lambda s: s["active"] and not s["binding"])
        assert current["state"] == "on" and current["switchOn"] and current["controller"] == "active"
        assert not current["controlsSensitive"], "Locked controls must not alter the prepared layout"
        action("Unlock")
        current = wait(lambda s: s["binding"] and s["controlsSensitive"])
        assert current["state"] == "on", "Unlock must retain the manually prepared layout"
        action("Toggle")
        current = wait(lambda s: s["state"] == "off")
        assert not current["switchOn"] and current["controller"] == "inactive"
        action("Toggle")
        wait(lambda s: s["state"] == "on")
        action("PressKeys", GLib.Variant("(au)", ([Gdk.KEY_Super_L, Gdk.KEY_Shift_L, Gdk.KEY_F12],)))
        current = wait(lambda s: s["state"] == "off")
        assert not current["switchOn"]
        action("Settings")
        assert snapshot()["preferencesRequested"] == 1
        action("Toggle")
        wait(lambda s: s["state"] == "on")
        action("Disable")
        current = wait(lambda s: not s["active"] and s["panelRemoved"] and s["controller"] == "inactive")
        assert current["signalsCleared"], "Every long-lived signal must be disconnected"
        assert current["destroyedWidgets"] == dict(icon=1, status=1, toggle=1, preferences=1)
        action("Enable")
        wait(lambda s: s["active"] and s["state"] == "off")
        action("FailNext")
        action("Toggle")
        wait(lambda s: s["state"] == "error")
        action("Toggle")
        wait(lambda s: s["state"] == "off")
        print("PASS: manual tray switch, default off, remote independence, restore shortcut, failure recovery and disable/re-enable", flush=True)

        def prefs_action(method, args=None):
            return call("org.local.TeamViewer2K.PreferencesTest", "/org/local/TeamViewer2K/PreferencesTest",
                        "org.local.TeamViewer2K.PreferencesTest", method, args)

        def prefs_snapshot():
            return json.loads(prefs_action("Snapshot")[0])

        env = dict(os.environ, WAYLAND_DISPLAY="teamviewer-2k-test", GDK_BACKEND="wayland",
                   GI_TYPELIB_PATH="/usr/lib/gnome-shell/girepository-1.0", LD_LIBRARY_PATH="/usr/lib/gnome-shell")
        prefs = subprocess.Popen(["gjs", "-m", str(root / "tests/prefs-runner.js"), str(extension)],
                                 env=env, stdout=log, stderr=log)
        if os.environ.get("TEST_REQUIREMENTS_ONLY") == "1":
            current = wait(lambda s: s["mapped"] and 'Requirements not met' in s["requirementTitles"], prefs_snapshot)
            assert not current["rows"] and current.get("status") is None, 'Display settings must not be accessible'
            assert any('System Python' in title for title in current["issueTitles"])
            assert any('install python3' in command for command in current["commands"])
            prefs_action("Retry")
            current = wait(lambda s: len(s["rows"]) == 1, prefs_snapshot)
            assert 'Requirements not met' not in current["requirementTitles"]
            print("PASS: missing dependency replaces settings with actionable instructions; Check again opens settings after recovery", flush=True)
            raise SystemExit(0)
        current = wait(lambda s: len(s["rows"]) == 1, prefs_snapshot)
        assert 'Current primary display' in current["rows"][0]["subtitle"]
        subprocess.run(["gsettings", "--schemadir", str(extension / "schemas"), "set",
                        "org.gnome.shell.extensions.teamviewer-2k", "replacement-monitor", "'HDMI-1'"], check=True)
        prefs.terminate(); prefs.wait(timeout=5)
        prefs = subprocess.Popen(["gjs", "-m", str(root / "tests/prefs-runner.js"), str(extension)],
                                 env=env, stdout=log, stderr=log)
        wait(lambda s: len(s["rows"]) == 1 and 'HDMI-1' in s["rows"][0]["subtitle"], prefs_snapshot)
        prefs_action("Replace", GLib.Variant("(us)", (0, '')))
        prefs_action("Resolution", GLib.Variant("(uuu)", (0, 1920, 1200)))
        prefs_action("Add")
        prefs_action("Resolution", GLib.Variant("(uuu)", (1, 1600, 900)))
        prefs_action("Add")
        prefs_action("Primary", GLib.Variant("(u)", (2,)))
        prefs_action("Save")
        current = wait(lambda s: len(s["profiles"]) == 3 and s["profiles"][1]["primary"], prefs_snapshot)
        assert current["profiles"][0] == dict(width=1920, height=1200, replace='', primary=False)
        assert current["profiles"][1]['width'] == 1600
        prefs_action("Remove", GLib.Variant("(u)", (2,)))
        prefs_action("Save")
        wait(lambda s: len(s["profiles"]) == 2 and len(s["rows"]) == 2, prefs_snapshot)
        prefs_action("Replace", GLib.Variant("(us)", (0, '@primary')))
        prefs_action("Replace", GLib.Variant("(us)", (1, '@primary')))
        prefs_action("Save")
        current = wait(lambda s: 'at most once' in s["status"], prefs_snapshot)
        assert len(current["profiles"]) == 2 and current["profiles"][0]['replace'] == ''
        prefs_action("Reset")
        prefs_action("Save")
        wait(lambda s: len(s["profiles"]) == 1 and s["profiles"][0]['replace'] == '@primary', prefs_snapshot)
        prefs_action("SetShortcut", GLib.Variant("(s)", ("<Primary><Alt>F11",)))
        wait(lambda s: s["shortcut"] == ["<Primary><Alt>F11"], prefs_snapshot)
        prefs_action("ResetShortcut")
        current = wait(lambda s: s["shortcut"] == ["<Super><Shift>F12"], prefs_snapshot)
        print("PASS: dynamic display editor, legacy selection, custom resolutions, append, primary, remove, duplicate rejection, reset and shortcut settings", flush=True)
        assert not current["hasAutomatic"], "Automatic must be absent from Settings"
        action("Capture", GLib.Variant("(s)", ("/tmp/virtual-displays-settings.png",)))
    except Exception:
        log.flush(); log.seek(0)
        print(log.read()[-14000:], flush=True)
        raise
    finally:
        for process in (prefs, shell, pipewire):
            if process and process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait()
        log.close()
