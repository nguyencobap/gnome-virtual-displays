export const state = {controller: 'inactive', requested: [], fail: false, notify: null};
export async function setEnabled(_directory, enabled, changed) {
    state.requested.push(enabled);
    if (state.fail) {
        state.fail = false;
        throw new Error('Simulated helper failure');
    }
    state.controller = enabled ? 'active' : 'inactive';
    state.notify = changed;
    changed(enabled ? 'on' : 'off');
}
