#!/usr/bin/python3
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import json

root = Path(__file__).resolve().parents[1]
metadata = json.loads((root / "extension/metadata.json").read_text())
version = subprocess.check_output(["gnome-shell", "--version"], text=True).strip()
major = version.split()[2].split(".")[0]
assert major in metadata["shell-version"], f"Unsupported test environment: {version}"
expected = os.environ.get("EXPECTED_SHELL_VERSION")
assert not expected or major == expected, f"Expected Shell {expected}, got {version}"
print(f"PASS: {version} matches metadata and CI target", flush=True)

with tempfile.TemporaryDirectory(prefix="teamviewer-2k-test-bus-") as temporary:
    root = Path(temporary)
    env = os.environ.copy()
    for key in ("XDG_RUNTIME_DIR", "XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        directory = root / key
        directory.mkdir(mode=0o700)
        env[key] = str(directory)
    env["GIO_USE_VFS"] = "local"
    env.pop("GNOME_KEYRING_CONTROL", None)
    script = sys.argv[1] if len(sys.argv) > 1 else "check-shell.py"
    result = subprocess.run(["dbus-run-session", "--", sys.executable,
                             str(Path(__file__).with_name(script))],
                            env=env, text=True, capture_output=True, timeout=90)
    print(result.stdout)
    if result.returncode:
        print(result.stderr[-10000:])
    raise SystemExit(result.returncode)
