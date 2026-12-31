// Concertify-Bereich (Issue #774). Aufruf: node frontend/tests/test_concertify.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const src = fs.readFileSync(path.join(__dirname, '..', 'concertify.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const f = new Function('document', 'window',
    src + '; return { concertifyGruppieren, concertifyPasst, concertifyLiedText, concertifyDatum, concertifyAbend, concertifySpotifyLink };')({ getElementById: () => null }, {});

const k = (act, datum, festival = '') => ({ datum, festival, ort: 'Halle', stadt: 'Musterstadt', buehne: '', von: '', bis: '', acts: [{ name: act, setlist: null }] });
const gruppen = f.concertifyGruppieren([k('Band A', '2027-02-01'), k('Band B', '2027-02-01'),
    k('Band C', '2027-06-05', 'Fest'), k('Band D', '2027-06-05', 'Fest'), k('Band E', '2027-06-06', 'Fest')]);
assert.deepEqual(gruppen.map((g) => [g.titel, g.acts.length]), [['Band A', 1], ['Band B', 1], ['Fest', 2], ['Fest', 1]]);
assert.equal(gruppen[0].ort, 'Halle, Musterstadt');
assert.ok(f.concertifyPasst(gruppen[2], 'band d') && f.concertifyPasst(gruppen[2], ' ') && !f.concertifyPasst(gruppen[2], 'band a'));
assert.equal(f.concertifyLiedText({ titel: 'X', zugabe: true, gespielt: 4, aus_setlist: true }, 5), 'X (Zugabe, bei 4 von 5 Konzerten)');
assert.equal(f.concertifyLiedText({ titel: 'X', gespielt: 0, aus_setlist: false }, 0), 'X (beliebt, nicht aus einer Setlist)');
assert.match(f.concertifyDatum('2027-02-01'), /01\.02\.2027/);
assert.equal(f.concertifyDatum('unbekannt'), 'unbekannt');
assert.deepEqual(f.concertifyAbend({ acts: [{ name: 'Haupt' }, { name: 'Erste' }, { name: 'Zweite' }] }).map((a) => a.name),
    ['Erste', 'Zweite', 'Haupt']);
assert.equal(f.concertifySpotifyLink('Abc1234567890'), 'spotify:playlist:Abc1234567890');
assert.equal(f.concertifySpotifyLink('x/../y'), '');
// Dieselben Reiter in derselben Reihenfolge wie in der Browser-App.
const vorlage = fs.readFileSync(path.join(__dirname, '..', '..', '..', 'concertify', 'templates', 'index.html'), 'utf8');
const reiter = [...vorlage.matchAll(/<label class="tab-btn"[^>]*>([^<]+)</g)].map((m) => m[1]);
const hier = [...html.matchAll(/id="concertify-tab-[a-z]+"[^>]*>([^<]+)</g)].map((m) => m[1]);
assert.equal(reiter.length, 3);
assert.deepEqual(hier, reiter);
const css = fs.readFileSync(path.join(__dirname, '..', 'style.css'), 'utf8');
assert.match(css.match(/\.sonos-body \{[^}]*\}/)[0], /min-height: 0;\s*overflow-y: auto;/, 'Inhalt muss scrollen');
for (const id of ['inhalt', 'bereich-mix', 'bereich-abend', 'bereich-playlists', 'abend-wahl', 'abend', 'playlists-status', 'playlists-liste', 'status', 'suche', 'liste', 'frueher', 'frueher-titel', 'frueher-liste', 'close', 'sheet']) {
    assert.ok(html.includes(`id="concertify-${id}"`), id);
}
assert.ok(html.includes('id="tab-btn-concertify"') && html.includes('concertify.js?v='));
assert.ok(!/innerHTML/.test(src));
console.log('Concertify: alle Prüfungen bestanden.');

require('node:test')('PC-Kopie einmal laden, Fehler melden und erneut versuchen', async () => {
    const element = () => ({ value: '', replaceChildren() {}, append() {}, addEventListener(name, fn) { this[name] = fn; } });
    const nodes = {};
    const get = id => nodes[id] ??= element();
    const win = {};
    let count = 0;
    const request = async (_, options) => {
        assert.equal(options.cache, 'no-store');
        count++;
        return { ok: count !== 2, json: async () => ({
            ok: true, stand: count === 1 ? '2026-12-01' : '', kommende: [], vergangene: [], playlists: []
        }) };
    };
    new Function('document', 'window', 'fetch', src)({ getElementById: get, createElement: element }, win, request);
    const button = get('concertify-neu');
    const status = get('concertify-stand');
    await Promise.all([win.concertifyOeffnen(), button.click()]);
    assert.equal(count, 1);
    assert.match(status.textContent, /01\.12\.2026/);
    await button.click();
    assert.match(status.textContent, /bisherige/);
    assert.equal(button.disabled, false);
    await button.click();
    assert.match(status.textContent, /ohne Datumsangabe/);
});
