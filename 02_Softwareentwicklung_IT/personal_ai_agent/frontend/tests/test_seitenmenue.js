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
// Verlauf wie im Browser: Zurück meldet sich über popstate
const verlauf = [];
let popstate, weitergereicht = 0;
const zurueck = () => {
    verlauf.pop();
    let gestoppt = false;
    popstate?.({stopImmediatePropagation() { gestoppt = true; }});
    if (!gestoppt) weitergereicht += 1;
};
const history = {pushState(s) { verlauf.push(s); }, back: zurueck};
const window = {addEventListener(event, fn) { if (event === 'popstate') popstate = fn; }};
const run = () => vm.runInNewContext(code, {document, history, window, fensterAbgleichen() {}, appAktiviereTab(id) { active = id; }});
run(); // Einzelne Module dürfen fehlen
const menu = element('seitenmenue');
const opener = element('seitenmenue-oeffnen');
const nav = element('modul-tab-bar');
element('seitenmenue-schliessen');
const tabs = ['chat', 'erzaehlen', 'gruppen', 'alltag', 'sonos', 'concertify', 'readfree', 'orbit'];
const buttons = tabs.map(id => element('tab-btn-' + id));
nav.querySelectorAll = () => buttons;
menu.querySelector = () => buttons[0];
menu.showModal = () => { menu.open = true; };
menu.close = () => { menu.open = false; }; // das close-Ereignis kommt im Browser erst mit dem nächsten Bild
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
    assert.equal(verlauf.length, 0); // kein leerer Zurück-Schritt bleibt übrig
}
// Escape schließt der Browser selbst, danach kommt das Ereignis; ein verspätetes stört ein neu offenes Menü nicht
opener.click();
menu.open = false;
menu.listeners.close();
assert.equal(opener['aria-expanded'], 'false');
assert.equal(verlauf.length, 0);
opener.click();
menu.listeners.close();
assert.equal(opener['aria-expanded'], 'true');
assert.equal(verlauf.length, 1);
elements['seitenmenue-schliessen'].click();
assert.equal(menu.open, false);
assert.equal(verlauf.length, 0);
// Zurück-Taste schließt nur das Menü, der offene Bereich bleibt
active = 'alltag';
opener.click();
assert.equal(verlauf.length, 1);
zurueck();
assert.equal(menu.open, false);
assert.equal(opener['aria-expanded'], 'false');
assert.equal(active, 'alltag');
assert.equal(weitergereicht, 0);
zurueck(); // ohne Menü bekommen die Bereiche das Ereignis wie bisher
assert.equal(weitergereicht, 1);
// Sprachbedienung: Bereich direkt wählen, ohne das Menü zu öffnen
buttons[4].click();
assert.equal(active, 'sonos');
const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
const dialog = html.match(/<dialog id="seitenmenue"[^>]*>[\s\S]*?<\/dialog>/);
assert.ok(dialog);
assert.doesNotMatch(dialog[0], /schlaf/i);
assert.match(html, /<button id="alltag-ur-schlaf"[^>]*>[^<]*Schlaf<\/button>/);
