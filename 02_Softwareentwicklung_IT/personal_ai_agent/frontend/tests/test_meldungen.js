// Neue WhatsApp-Nachrichten (Issue #519): Schalter im Checks-Fenster.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const code = fs.readFileSync(path.join(__dirname, '..', 'meldungen.js'), 'utf8');

function bau(stand) {
    const geschaltet = [], attribute = {}, horcher = {};
    const knopf = {
        hidden: true, textContent: '',
        setAttribute: (n, w) => { attribute[n] = w; }, getAttribute: n => attribute[n],
        addEventListener: (e, f) => { horcher[e] = f; },
    };
    const window = stand ? { HeyAgentMeldungen: { stand: () => JSON.stringify(stand), schalten: an => geschaltet.push(an) } } : {};
    vm.runInNewContext(code, { window, document: { getElementById: () => knopf, addEventListener() {} } });
    return { knopf, horcher, geschaltet };
}

test('ohne Android-App bleibt der Schalter verborgen', () => {
    assert.equal(bau(null).knopf.hidden, true);
});

test('zeigt aus, fehlenden Zugriff und Anzahl', () => {
    assert.match(bau({ an: false, zugriff: true, anzahl: 0 }).knopf.textContent, /: aus$/);
    assert.match(bau({ an: true, zugriff: false, anzahl: 0 }).knopf.textContent, /Benachrichtigungszugriff in Android fehlt/);
    assert.match(bau({ an: true, zugriff: true, anzahl: 4 }).knopf.textContent, /^✓ .* 4 aus den letzten 12 Stunden$/);
});

test('schaltet ein und aus', () => {
    const s = bau({ an: false, zugriff: true, anzahl: 0 });
    s.horcher.click();
    s.horcher.click();
    assert.deepEqual(s.geschaltet, [true, false]);
});
