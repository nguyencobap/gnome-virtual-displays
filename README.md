# Virtual Displays

A GNOME Shell 50 extension for manually creating configurable virtual displays
and restoring the original layout. It has no remote detection, automatic mode,
TeamViewer dependency or connection to Screen Privacy.

## Controls

- **Virtual displays** in the panel turns the saved display configuration on/off.
- It starts off whenever the extension is enabled. Connecting or disconnecting a
  remote application does not change manual state.
- **Super+Shift+F12** restores physical displays without enabling anything. The
  shortcut is configurable in Settings.
- Disabling the extension stops its helper and restores the original layout.
- Manually enabled displays remain active across screen lock to preserve the
  prepared capture layout. Settings and the restore shortcut are unavailable
  while locked and become available again after unlocking.

Turn virtual displays on **before connecting the remote viewer**, and wait for
**Virtual displays are active**. If already connected, disconnect and reconnect
after the new layout is active. TeamViewer and other viewers can select their
capture region before GNOME reports a remote session; creating monitors only at
that later event cannot update a capture region the viewer already selected.

## Display configuration

Use **+** in Settings to add and the trash button to remove an entry. Each entry
has width/height in pixels and a **Replace** choice: a physical display,
**Current primary display**, or **Add alongside physical displays**.

**Primary display** selects a virtual display or keeps the physical primary when
possible. If a replaced physical display was primary, a virtual display is chosen
as primary automatically. Only one primary is allowed.

**Save** persists the list; changes apply the next time virtual displays are
turned on. Reset restores one 2560×1440 display replacing the current primary.
Existing display selection and shortcut settings are retained on upgrade.

There is no fixed limit on the number of entries. Simultaneous displays depend
on Mutter, GPU/renderer limits, PipeWire and available memory. Width and height
are validated between 1 and 16384 pixels. Duplicate/missing replacement targets
and multiple primary displays are rejected. Unmirror a display before replacing it.

Append-only activation preserves physical positions and modes. Replacement
activation arranges active displays side by side to avoid gaps/overlaps caused
by different resolutions. Original modes, scale, rotation, positions and primary
selection are restored when switched off. Windows may move with layout changes.

## Ownership and recovery

There is no systemd service or always-running controller. When turned on, the
extension directly launches one owned helper for all virtual displays. Closing
its stdin pipe ends the helper; a mode-0600 layout snapshot supports restoration
after unexpected exit. The helper owns its streams in one Mutter session.

The existing UUID `teamviewer-2k@nguyencobap.github.io`, schema identifier and
runtime snapshot path remain only for upgrade/recovery compatibility. They do
not require TeamViewer to be installed or running.

## Install

Download the ZIP from [GitHub Releases](https://github.com/nguyencobap/gnome-virtual-displays/releases),
or build it locally:

```sh
make package
gnome-extensions install --force dist/virtual-displays.shell-extension.zip
```

Log out and back in to load changed JavaScript, then enable **Virtual Displays**
in the Extensions app if needed. No logout or Shell restart is performed by the
installer. Display profiles and shortcut settings are preserved.

Settings checks system Python, PyGObject, GStreamer, `pipewiresrc`, `fakesink`,
PipeWire, a session manager (WirePlumber or pipewire-media-session), and the user
PipeWire socket. Missing requirements replace the configuration page with the
missing components and installation/start commands. **Copy command** copies a
command; **Check again** reruns the checks and opens configuration once they pass.
Commands are shown for Debian/Ubuntu, Fedora and Arch families; other systems
show package-manager guidance. Nothing is installed or started automatically.

## Checks

```sh
make check
python3 tests/check-ui.py
TEST_REQUIREMENTS_ONLY=1 TEST_MISSING_PYTHON=1 python3 tests/check-ui.py
python3 tests/check-ui.py check-dynamic.py
make package
```

Tests cover the manual tray switch, remote-session independence, default-off,
restore shortcut, profile editor, validation, arbitrary list sizes, child
ownership, queued disable and crash restoration. The native test runs isolated
Mutter, PipeWire and WirePlumber policy instances to create several displays,
verify prepared resolutions before remote-session start, and restore the exact
baseline layout including after a helper crash. It does not change the user's
live monitor layout.

Review starts in `extension/extension.js`, `extension/process.js`,
`extension/prefs.js` and `extension/helpers/layout.py`.

## CI and releases

Pushes to `main` and pull requests run `make ci` in a pinned Ubuntu 26.04 / GNOME
Shell 50 Docker environment. Checks include the display editor, dependency
warning/retry flow, native Mutter/PipeWire virtual displays, process recovery and
exact ZIP validation. The ZIP is available as the workflow's **extension** artifact.
Pinned GitHub Actions are used throughout.

Run the same environment locally:

```sh
docker build -t virtual-displays-ci -f .github/Dockerfile .
docker run --rm virtual-displays-ci
```

To release, update `version-name` in `extension/metadata.json`, commit it, and push
a matching tag:

```sh
git tag v0.5.2
git push origin main v0.5.2
```

CI rejects mismatched version tags. A passing tag build creates a GitHub Release
and attaches `virtual-displays.shell-extension.zip`. GNOME assigns its own
submission `version`; that field is not stored in source metadata.

## License

[GPL-3.0-or-later](LICENSE).
