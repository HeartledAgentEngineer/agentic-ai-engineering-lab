const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const src = fs.readFileSync(path.join(__dirname, '../app.js'), 'utf8');
const start = src.indexOf('(function seitenmenueEinrichten()');
assert.ok(start >= 0);
const code = src.slice(start, src.indexOf('})();', start) + 5);
const elements = {};
let focused, active;
const document = {getElementById: id => elements[id]};
function element(id) {
    const listeners = {};
    return elements[id] = {
        addEventListener(event, fn) { listeners[event] = fn; },
        click() { listeners.click({target: this}); },
        focus() { focused = id; },
        setAttribute(k, v) { this[k] = v; },
        listeners
    };
}
const run = () => vm.runInNewContext(code, {document, appAktiviereTab(id) { active = id; }});
run(); // Einzelne Module dürfen fehlen
const menu = element('seitenmenue');
const opener = element('seitenmenue-oeffnen');
const nav = element('modul-tab-bar');
const tabs = ['chat', 'erzaehlen', 'gruppen', 'alltag', 'sonos', 'orbit'];
const buttons = tabs.map(id => element('tab-btn-' + id));
nav.querySelectorAll = () => buttons;
menu.querySelector = () => buttons[0];
menu.showModal = () => { menu.open = true; };
menu.close = () => { menu.open = false; menu.listeners.close(); };
const sleep = element('seitenmenue-schlaf');
element('alltag-ur-schlaf').click = () => { active += '/schlaf'; };
run();
for (const [index, button] of buttons.entries()) {
    opener.click();
    assert.equal(menu.open, true);
    assert.equal(focused, 'tab-btn-chat');
    nav.listeners.keydown({key:'ArrowUp', currentTarget:nav, target:buttons[0], preventDefault() {}});
    assert.equal(focused, 'tab-btn-orbit');
    button.click();
    assert.equal(active, tabs[index]);
    assert.equal(menu.open, false);
    assert.equal(opener['aria-expanded'], 'false');
}
opener.click();
sleep.click();
assert.equal(active, 'alltag/schlaf');
assert.equal(menu.open, false);
