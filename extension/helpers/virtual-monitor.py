#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
from pathlib import Path
import signal
import sys
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, GLibUnix, Gst
from layout import build_layout, monitor_config, parse_displays, replacement_targets

# Retain the recovery path so an upgrade can recover an earlier active layout.
STATE = Path(os.environ["XDG_RUNTIME_DIR"]) / "teamviewer-virtual-monitor.json"


def main():
    Gst.init(None)
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    destination = "org.gnome.Mutter.ScreenCast"
    session_interface = destination + ".Session"
    session = None
    pipelines = []
    subscriptions = []
    failed = False
    loop = GLib.MainLoop()
    stopping = False
    display_name = "org.gnome.Mutter.DisplayConfig"
    display_path = "/org/gnome/Mutter/DisplayConfig"

    def display_state():
        return bus.call_sync(display_name, display_path, display_name, "GetCurrentState",
                             None, None, 0, 5000, None).unpack()

    def apply_config(config):
        # Send primary first for both activation and restoration; Mutter otherwise misassigns it.
        config = sorted(config, key=lambda item: not item[4])
        for attempt in range(5):
            current = display_state()
            try:
                bus.call_sync(display_name, display_path, display_name, "ApplyMonitorsConfig",
                    GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})", (current[0], 1, config,
                        {"layout-mode": GLib.Variant("u", current[3]["layout-mode"])})),
                    None, 0, 5000, None)
                return
            except GLib.Error as error:
                if "stale information" not in error.message or attempt == 4:
                    raise
                time.sleep(.05)

    owner = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                         "GetNameOwner", GLib.Variant("(s)", (display_name,)), None, 0, 5000, None).unpack()[0]

    def restore_layout():
        if STATE.exists():
            saved = json.loads(STATE.read_text())
            if saved["owner"] == owner:
                apply_config(saved["config"])
                print("Original physical monitor layout restored", flush=True)
            STATE.unlink(missing_ok=True)

    restore_layout()
    if sys.argv[1:] == ["--restore"]:
        return 0
    if sys.argv[1:] == ["--parent-pipe"]:
        GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_HUP | GLib.IO_ERR,
                          lambda *_: stop())
    elif sys.argv[1:]:
        raise SystemExit("Usage: virtual-monitor.py [--restore | --parent-pipe]")

    legacy = os.environ.get("TEAMVIEWER_2K_REPLACE_MONITOR", "") or "@primary"
    raw = os.environ.get("VIRTUAL_DISPLAYS_CONFIG", json.dumps([
        {"width": 2560, "height": 1440, "replace": legacy, "primary": True}]))
    try:
        displays = parse_displays(raw)
        if not displays:
            raise ValueError("Add a virtual display in Settings first")
        original = display_state()
        original_config = monitor_config(original)
        replacement_targets(original_config, displays)
    except (ValueError, StopIteration) as error:
        print(f"Invalid display configuration: {error}", file=sys.stderr, flush=True)
        return 1
    original_connectors = {spec[0] for spec, _modes, _properties in original[1]}
    connectors = []
    attempts = 0

    def configure_layout():
        nonlocal attempts, failed
        attempts += 1
        try:
            current = display_state()
            active = {spec[0] for item in current[2] for spec in item[5]}
            sizes = {spec[0]: next((tuple(mode[1:3]) for mode in modes if mode[6].get("is-current")), None)
                     for spec, modes, _properties in current[1]}
            if (len(connectors) != len(displays) or not set(connectors).issubset(active) or
                    any(sizes.get(connector) != (display["width"], display["height"])
                        for display, connector in zip(displays, connectors))):
                if attempts < 100:
                    return GLib.SOURCE_CONTINUE
                raise ValueError("Virtual displays did not become active")
            config = build_layout(original_config, current, displays, connectors)
            apply_config(config)
            print('{"state":"on"}', flush=True)
            print(f"Active virtual displays: {len(displays)}", flush=True)
        except (GLib.Error, ValueError, KeyError, StopIteration) as error:
            print(f"Monitor layout failed: {error}", file=sys.stderr, flush=True)
            failed = True
            loop.quit()
        return GLib.SOURCE_REMOVE

    def pipeline_message(_message_bus, message):
        nonlocal failed
        if message.type == Gst.MessageType.ERROR:
            error, _debug = message.parse_error()
            print(f"Virtual display failed: {error.message}", file=sys.stderr, flush=True)
            failed = True
            loop.quit()
        elif message.type == Gst.MessageType.EOS:
            failed = True
            loop.quit()

    def start_stream(stream, display):
        def stream_added(_connection, _sender, _path, _interface, _member, parameters):
            nonlocal failed
            try:
                node_id = parameters.unpack()[0]
                pipeline = Gst.parse_launch(f"pipewiresrc path={node_id} ! "
                    f"video/x-raw,width={display['width']},height={display['height']} ! fakesink sync=false")
                pipelines.append(pipeline)
                messages = pipeline.get_bus()
                messages.add_signal_watch()
                messages.connect("message", pipeline_message)
                if pipeline.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
                    raise ValueError("Could not start virtual display stream")
            except (GLib.Error, ValueError) as error:
                print(str(error), file=sys.stderr, flush=True)
                failed = True
                loop.quit()
        subscriptions.append(bus.signal_subscribe(destination, destination + ".Stream", "PipeWireStreamAdded",
                                                   stream, None, 0, stream_added))

    def stop():
        nonlocal stopping
        stopping = True
        loop.quit()
        return GLib.SOURCE_REMOVE

    for signum in (signal.SIGINT, signal.SIGTERM):
        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signum, stop)
    try:
        temporary = STATE.with_suffix(".tmp")
        temporary.write_text(json.dumps({"owner": owner, "config": original_config}))
        temporary.chmod(0o600)
        temporary.replace(STATE)
        session = bus.call_sync(destination, "/org/gnome/Mutter/ScreenCast", destination, "CreateSession",
                               GLib.Variant("(a{sv})", ({},)), None, 0, 5000, None).unpack()[0]
        # Fixed modes create each monitor during Stream.Start, before capture negotiation.
        bus.call_sync(destination, session, session_interface, "Start", None, None, 0, 5000, None)
        for display in displays:
            stream = bus.call_sync(destination, session, session_interface, "RecordVirtual",
                GLib.Variant("(a{sv})", ({
                    "is-platform": GLib.Variant("b", True),
                    "modes": GLib.Variant("aa{sv}", [{
                        "size": GLib.Variant("(uu)", (display["width"], display["height"])),
                        "refresh-rate": GLib.Variant("d", 60.0),
                        "is-preferred": GLib.Variant("b", True),
                    }]),
                },)),
                None, 0, 5000, None).unpack()[0]
            start_stream(stream, display)
            bus.call_sync(destination, stream, destination + ".Stream", "Start", None, None, 0, 5000, None)
            deadline = time.monotonic() + 10
            before = original_connectors | set(connectors)
            while time.monotonic() < deadline:
                found = [spec[0] for spec, _modes, _properties in display_state()[1] if spec[0] not in before]
                if len(found) > 1:
                    raise ValueError("Another virtual display appeared during setup; retry activation")
                if found:
                    connectors.append(found[0])
                if GLib.MainContext.default().pending():
                    GLib.MainContext.default().iteration(False)
                if stopping:
                    raise ValueError("Activation cancelled")
                if failed:
                    raise ValueError("Virtual display stream failed")
                if found:
                    break
                time.sleep(.05)
            else:
                raise ValueError("Virtual display did not appear")
        if not stopping:
            GLib.timeout_add(100, configure_layout)
            loop.run()
    except (GLib.Error, ValueError) as error:
        print(f"Virtual display setup failed: {error}", file=sys.stderr, flush=True)
        failed = not stopping
    finally:
        for pipeline in pipelines:
            pipeline.set_state(Gst.State.NULL)
        for subscription in subscriptions:
            bus.signal_unsubscribe(subscription)
        if session:
            try:
                bus.call_sync(destination, session, session_interface, "Stop", None, None, 0, 5000, None)
            except GLib.Error as error:
                print(f"Session cleanup: {error.message}", file=sys.stderr, flush=True)
        try:
            # Stop schedules an idle monitor reload; restoring before it can lose the saved layout.
            deadline = time.monotonic() + 10
            while any(spec[0] in connectors for spec, _modes, _properties in display_state()[1]):
                if time.monotonic() >= deadline:
                    raise ValueError("Virtual displays did not disappear before layout restoration")
                time.sleep(.05)
            restore_layout()
        except (GLib.Error, ValueError) as error:
            print(f"Layout restore failed: {error}", file=sys.stderr, flush=True)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
