// Weckwort (Issue #11): Schalter und Gesprächsbeginn.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const code = fs.readFileSync(path.join(__dirname, '..', 'weckwort.js'), 'utf8');

function bau(stand, client) {
    const geschaltet = [], attribute = {}, horcher = {};
    const knopf = {
        hidden: true, textContent: '',
        setAttribute: (n, w) => { attribute[n] = w; }, getAttribute: n => attribute[n],
        addEventListener: (e, f) => { horcher[e] = f; },
    };
    const window = { liveVoiceClient: client };
    if (stand) window.HeyAgentWeckwort = { stand: () => JSON.stringify(stand), schalten: an => geschaltet.push(an) };
    vm.runInNewContext(code, { window, atob, Uint8Array, document: { getElementById: () => knopf, addEventListener() {} } });
    return { knopf, attribute, horcher, geschaltet, window };
}
const BEREIT = { an: true, laeuft: true, mikrofon: true, nach_vorn: true, treffer: 0 };

test('ohne Android-App bleibt der Schalter verborgen', () => {
    assert.equal(bau(null).knopf.hidden, true);
});

test('sagt, was zum Zuhören noch fehlt', () => {
    assert.equal(bau(BEREIT).knopf.textContent, '✓ Auf „Hey Orbi“ hören');
    assert.match(bau({ ...BEREIT, mikrofon: false }).knopf.textContent, /Mikrofon noch nicht erlaubt/);
    assert.match(bau({ ...BEREIT, laeuft: false }).knopf.textContent, /läuft gerade nicht/);
    assert.match(bau({ ...BEREIT, nach_vorn: false }).knopf.textContent, /Meldung antippen/);
});

test('schaltet ein und aus', () => {
    const s = bau({ ...BEREIT, an: false, laeuft: false });
    assert.match(s.knopf.textContent, /: aus$/);
    s.horcher.click();
    s.horcher.click();
    assert.deepEqual(s.geschaltet, [true, false]);
});

test('nach dem Weckwort beginnt genau ein Gespräch, ohne den Telefonmodus zu erzwingen', () => {
    const rufe = [];
    const client = {
        isCallActive: false,
        deepLinkAutoAnwenden: s => rufe.push(s),
        startCall(o) { this.isCallActive = true; rufe.push('carMode' in o, o.frage); },
    };
    const s = bau(null, client);
    assert.equal(s.window.orbiWeckwortGehoert(), true);
    assert.equal(s.window.orbiWeckwortGehoert(), false);
    assert.deepEqual(rufe, [false, null]);
});

test('die schon gesprochene Frage geht unverändert mit', () => {
    let frage;
    const client = { isCallActive: false, deepLinkAutoAnwenden() {}, startCall(o) { frage = o.frage; } };
    bau(BEREIT, client).window.orbiWeckwortGehoert(Buffer.from([1, 0, 255, 127]).toString('base64'));
    assert.deepEqual([...new Uint8Array(frage)], [1, 0, 255, 127]);
});
