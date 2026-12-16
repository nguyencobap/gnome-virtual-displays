#!/usr/bin/python3
"""Validate the exact release bundle, version identity and GPL license."""
import json
import os
from pathlib import Path
import zipfile

root = Path(__file__).resolve().parents[1]
metadata = json.loads((root / "extension/metadata.json").read_text())
assert metadata["name"] == "Virtual Displays"
assert metadata["uuid"] == "teamviewer-2k@nguyencobap.github.io"
assert metadata["url"] == "https://github.com/nguyencobap/gnome-virtual-displays"
assert metadata["shell-version"] == ["50"]
assert "version" not in metadata, "GNOME assigns the submission version"
if os.environ.get("GITHUB_REF_TYPE") == "tag":
    assert os.environ["GITHUB_REF_NAME"] == f"v{metadata['version-name']}", "Tag must match version-name"

runtime = {"extension.js", "process.js", "prefs.js", "metadata.json",
           "helpers/layout.py", "helpers/virtual-monitor.py", "helpers/check-dependencies.py",
           "schemas/org.gnome.shell.extensions.teamviewer-2k.gschema.xml", "stylesheet.css"}
with zipfile.ZipFile(root / "dist/virtual-displays.shell-extension.zip") as archive:
    files = {name for name in archive.namelist() if not name.endswith("/")}
    assert files == runtime | {"LICENSE"}, files
    assert archive.read("LICENSE") == (root / "LICENSE").read_bytes()
    for filename in runtime:
        assert archive.read(filename) == (root / "extension" / filename).read_bytes(), filename
print(f"PASS: publishable {metadata['version-name']} ZIP contains exact runtime sources and GPL license")
