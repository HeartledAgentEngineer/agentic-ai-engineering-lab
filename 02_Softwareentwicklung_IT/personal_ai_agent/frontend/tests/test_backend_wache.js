// Backend-Wache (Issue #17): Schalter im Checks-Fenster.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const code = fs.readFileSync(path.join(__dirname, '..', 'backend_wache.js'), 'utf8');

function bau(stand) {
    const geschaltet = [], attribute = {}, horcher = {};
    const knopf = {
        hidden: true, textContent: '',
        setAttribute: (n, w) => { attribute[n] = w; }, getAttribute: n => attribute[n],
        addEventListener: (e, f) => { horcher[e] = f; },
    };
    const window = stand === undefined ? {} : { HeyAgentWache: {
        stand: () => (typeof stand === 'string' ? stand : JSON.stringify(stand)), schalten: an => geschaltet.push(an),
    } };
    vm.runInNewContext(code, { window, document: { getElementById: () => knopf, addEventListener() {} } });
    return { knopf, attribute, horcher, geschaltet };
}

test('ohne Android-App und bei unlesbarem Stand bleibt der Schalter verborgen', () => {
    assert.equal(bau(undefined).knopf.hidden, true);
    assert.equal(bau('kaputt').knopf.hidden, true);
});

test('zeigt Zustand und Neustarts', () => {
    const s = bau({ an: true, ergebnis: 'ANGESTOSSEN', neustarts: 3, neustart_ms: 1798466460000 });
    assert.equal(s.knopf.hidden, false);
    assert.equal(s.attribute['aria-pressed'], 'true');
    assert.match(s.knopf.textContent, /^✓ .*3-mal angestoßen, zuletzt /);
});

test('meldet einen nicht möglichen Start', () => {
    assert.match(bau({ an: true, ergebnis: 'NICHT_MOEGLICH', neustarts: 0, neustart_ms: 0 }).knopf.textContent, /nicht möglich/);
});

test('schaltet aus und wieder ein und zeigt es sofort', () => {
    const s = bau({ an: true, ergebnis: '', neustarts: 0, neustart_ms: 0 });
    s.horcher.click();
    assert.equal(s.attribute['aria-pressed'], 'false');
    assert.match(s.knopf.textContent, /: aus$/);
    s.horcher.click();
    assert.deepEqual(s.geschaltet, [false, true]);
});
