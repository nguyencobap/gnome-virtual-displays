// SPDX-License-Identifier: GPL-3.0-or-later
import St from 'gi://St';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {setEnabled} from './process.js';

export default class VirtualDisplaysExtension extends Extension {
    enable() {
        this._active = true;
        this._request = (this._request ?? 0) + 1;
        this._state = 'changing';
        this._settings = this.getSettings();
        this._button = new PanelMenu.Button(0.5, 'Virtual Displays');
        this._button.add_style_class_name('virtual-displays-panel-button');
        this._icon = new St.Icon({icon_name: 'video-display-symbolic', icon_size: 16,
            style_class: 'system-status-icon'});
        this._icon.set_style('icon-size: 16px; padding: 0; margin: 0;');
        this._button.add_child(this._icon);
        this._status = new PopupMenu.PopupMenuItem('Starting…', {reactive: false});
        this._toggle = new PopupMenu.PopupSwitchMenuItem('Virtual displays', false);
        this._toggleId = this._toggle.connect('toggled', (_item, enabled) => this._apply(enabled));
        this._preferences = new PopupMenu.PopupMenuItem('Settings');
        this._preferencesId = this._preferences.connect('activate', () => this.openPreferences());
        this._button.menu.addMenuItem(this._status);
        this._button.menu.addMenuItem(this._toggle);
        this._button.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._button.menu.addMenuItem(this._preferences);
        Main.panel.addToStatusArea(this.uuid, this._button);
        this._bindingRegistered = false;
        this._sessionId = Main.sessionMode.connect('updated', () => this._syncKeybinding());
        this._syncKeybinding();
        this._apply(false);
    }

    _syncKeybinding() {
        this._preferences.setSensitive(!Main.sessionMode.isLocked);
        this._toggle.setSensitive(!Main.sessionMode.isLocked && this._state !== 'changing');
        if (this._bindingRegistered)
            Main.wm.removeKeybinding('restore-displays');
        this._bindingRegistered = false;
        if (!Main.sessionMode.isLocked) {
            const action = Main.wm.addKeybinding('restore-displays', this._settings,
                Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
                Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW | Shell.ActionMode.POPUP,
                () => this._apply(false));
            this._bindingRegistered = action !== Meta.KeyBindingAction.NONE;
        }
    }

    _render() {
        if (!this._active)
            return;
        const description = {
            off: 'Virtual displays are off',
            on: 'Virtual displays are active',
            changing: 'Updating virtual displays…',
            error: 'Display state needs attention — turn off to restore',
        }[this._state];
        this._status.label.text = description;
        this._button.accessible_name = `Virtual Displays: ${description}`;
        if (this._state !== 'changing') {
            this._toggle.block_signal_handler(this._toggleId);
            this._toggle.setToggleState(['on', 'error'].includes(this._state));
            this._toggle.unblock_signal_handler(this._toggleId);
        }
        this._toggle.setSensitive(!Main.sessionMode.isLocked && this._state !== 'changing');
        this._icon.icon_name = this._state === 'error' ? 'dialog-warning-symbolic' :
            this._state === 'changing' ? 'content-loading-symbolic' :
                this._state === 'on' ? 'display-projector-symbolic' : 'video-display-symbolic';
    }

    async _apply(enabled) {
        const request = ++this._request;
        this._state = 'changing';
        this._render();
        try {
            const configured = this._settings.get_user_value('virtual-displays');
            const configuration = configured ? this._settings.get_string('virtual-displays') : JSON.stringify([
                {width: 2560, height: 1440, replace: this._settings.get_string('replacement-monitor') || '@primary', primary: true},
            ]);
            await setEnabled(this.path, enabled, state => {
                if (this._active && request === this._request) {
                    this._state = state;
                    this._render();
                }
            }, configuration);
        } catch (error) {
            if (!this._active || request !== this._request)
                return;
            this._state = 'error';
            this._render();
            Main.notifyError('Virtual Displays', error.message);
        }
    }

    disable() {
        // unlock-dialog keeps manually enabled virtual displays across screen lock,
        // preserving the prepared remote-capture layout; controls are disabled while locked.
        this._active = false;
        ++this._request;
        if (this._bindingRegistered)
            Main.wm.removeKeybinding('restore-displays');
        this._bindingRegistered = false;
        if (this._sessionId) {
            Main.sessionMode.disconnect(this._sessionId);
            this._sessionId = null;
        }
        // GNOME disable is synchronous; the shared queue finishes restoration after a pending start.
        setEnabled(this.path, false, () => {}).catch(error => console.error(error));
        if (this._toggleId) {
            this._toggle.disconnect(this._toggleId);
            this._toggleId = null;
        }
        if (this._toggle)
            this._toggle.destroy();
        this._toggle = null;
        if (this._preferencesId) {
            this._preferences.disconnect(this._preferencesId);
            this._preferencesId = null;
        }
        if (this._preferences)
            this._preferences.destroy();
        this._preferences = null;
        if (this._status)
            this._status.destroy();
        this._status = null;
        if (this._icon)
            this._icon.destroy();
        this._icon = null;
        if (this._button)
            this._button.destroy();
        this._button = null;
        this._settings = null;
    }
}
