#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only runtime dependency probe; print a JSON report for preferences."""
import json
import os
from pathlib import Path
import platform
import shutil
import stat


PACKAGES = {
    "debian": {
        "pygobject": ["python3-gi"], "gstreamer": ["gir1.2-gstreamer-1.0"],
        "pipewiresrc": ["gstreamer1.0-pipewire"], "fakesink": ["libgstreamer1.0-0"],
        "pipewire": ["pipewire"], "session-manager": ["wireplumber"],
    },
    "fedora": {
        "pygobject": ["python3-gobject"], "gstreamer": ["gstreamer1"],
        "pipewiresrc": ["pipewire-gstreamer"], "fakesink": ["gstreamer1"],
        "pipewire": ["pipewire"], "session-manager": ["wireplumber"],
    },
    "arch": {
        "pygobject": ["python-gobject"], "gstreamer": ["gstreamer"],
        "pipewiresrc": ["gst-plugin-pipewire"], "fakesink": ["gstreamer"],
        "pipewire": ["pipewire"], "session-manager": ["wireplumber"],
    },
}


def installation_commands(issues, release):
    identities = [release.get("ID", ""), *release.get("ID_LIKE", "").split()]
    family = next((name for name in ["debian", "fedora", "arch"] if name in identities), None)
    if "ubuntu" in identities:
        family = "debian"
    packages = []
    for issue in issues:
        for package in PACKAGES.get(family, {}).get(issue["id"], []):
            if package not in packages:
                packages.append(package)
    commands = []
    if packages:
        prefix = {"debian": "sudo apt update && sudo apt install ",
                  "fedora": "sudo dnf install ", "arch": "sudo pacman -S --needed "}[family]
        commands.append({"title": "Install required packages", "command": prefix + " ".join(packages)})
    if any(issue["id"] == "pipewire-service" for issue in issues) and shutil.which("systemctl"):
        manager = "wireplumber" if shutil.which("wireplumber") else "pipewire-media-session"
        if not shutil.which(manager):
            manager = "wireplumber"
        commands.append({"title": "Start the user session services",
                         "command": f"systemctl --user start pipewire {manager}"})
    return commands


def check_dependencies():
    issues = []

    def missing(name, title, detail):
        issues.append({"id": name, "title": title, "detail": detail})

    try:
        import gi
    except ImportError:
        missing("pygobject", "Python GObject bindings (PyGObject)",
                "The system Python cannot import gi. Install the bindings, then check again to verify GStreamer.")
    else:
        try:
            gi.require_version("Gst", "1.0")
            from gi.repository import Gst
            Gst.init(None)
        except (ImportError, ValueError, RuntimeError) as error:
            missing("gstreamer", "GStreamer Python bindings", f"Gst 1.0 is unavailable: {error}")
        else:
            for name, title in [("pipewiresrc", "GStreamer PipeWire source (pipewiresrc)"),
                                ("fakesink", "GStreamer core elements (fakesink)")]:
                if Gst.ElementFactory.find(name) is None:
                    missing(name, title, f"The required GStreamer element {name} is unavailable.")
    if not shutil.which("pipewire"):
        missing("pipewire", "PipeWire", "The PipeWire daemon executable is not installed.")
    if not any(shutil.which(name) for name in ["wireplumber", "pipewire-media-session"]):
        missing("session-manager", "PipeWire session manager", "Install WirePlumber to link the virtual display streams.")
    runtime = os.environ.get("PIPEWIRE_RUNTIME_DIR") or os.environ.get("XDG_RUNTIME_DIR", "")
    remote = os.environ.get("PIPEWIRE_REMOTE", "pipewire-0")
    socket = Path(remote) if remote.startswith("/") else Path(runtime) / remote
    try:
        available = (remote.startswith("/") or bool(runtime)) and stat.S_ISSOCK(socket.stat().st_mode)
    except OSError:
        available = False
    if not available:
        missing("pipewire-service", "PipeWire user session", "The user PipeWire socket is unavailable. Start the session services.")
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        release = {}
    return {"issues": issues, "commands": installation_commands(issues, release),
            "distribution": release.get("PRETTY_NAME", "this distribution")}


if __name__ == "__main__":
    print(json.dumps(check_dependencies()))
