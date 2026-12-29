// readFREE im Browser: Befehl, Suche in der ganzen Cloud, Vorlesen (Issues #726, #849). Erfundene Namen, kein Netz.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = {};
const node = () => ({ kinder: [], append(k) { this.kinder.push(k); }, replaceChildren() { this.kinder = []; }, querySelector() {},
    classList: { add() {} }, scrollIntoView() {} });
const document = { getElementById: id => elements[id] ??= node(), createElement: node };
const window = {};
let calls = [], suchen = [], befehl = {}, tab, gesprochen = [];
const PDF = { abschnitte: [{ text: 'Probe', id: 'aa', seite: 1 }] };
const T = (fileid, genau, name = 'P.pdf') => ({ fileid, genau, name, ordner: 'Wohnung', datum: '2026-05-05' });
const fetch = async (url, opt) => {
    const daten = JSON.parse(opt.body);
    calls.push([url, daten]);
    if (daten.fileid === 13) return { ok: false, status: 422, json: async () => ({ detail: 'Mit Passwort geschützt.' }) };
    return { ok: true, json: async () => url.endsWith('befehl') ? befehl : url.endsWith('suche') ? suchen.shift() : PDF };
};
vm.runInNewContext(fs.readFileSync(__dirname + '/../readfree.js', 'utf8'),
    { document, window, fetch, appAktiviereTab: id => tab = id, setTimeout: f => setImmediate(f) });
const ruhe = async () => { for (let i = 0; i < 12; i++) await new Promise(r => setImmediate(r)); };
const status = () => elements['rf-status'].textContent;

(async () => {
    assert.equal(await window.readfreeBefehl('Hallo'), false);
    assert.equal(calls.length, 0);                                   // ohne Stichwort keine Abfrage
    befehl = { aktion: 'chat' };
    assert.equal(await window.readfreeBefehl('Was ist ein PDF?'), false);

    // Erster Lauf: Ordner werden noch eingelesen, danach öffnet sich der eine genaue Treffer.
    calls = [];
    befehl = { aktion: 'pdf_suchen', parameter: { begriff: 'Probe', vorlesen: false } };
    suchen = [{ treffer: [T(8, true)], laeuft: true, erster: true, fertig: 1 }, { treffer: [T(8, true), T(9, false)], laeuft: false }];
    assert.equal(await window.readfreeBefehl('Such das PDF Probe in meiner Cloud'), true);
    await ruhe();
    assert.equal(tab, 'readfree');
    assert.deepEqual(calls.slice(1), [['/api/readfree/suche', { begriff: 'Probe' }],
        ['/api/readfree/suche', { begriff: 'Probe', nachfrage: true }], ['/api/readfree/cloud', { fileid: 8 }]]);
    assert.equal(elements['rf-steuerung'].hidden, false);
    window.HeyReader = { stop() {}, speak(text) { gesprochen.push(text); } };
    assert.deepEqual(gesprochen, []);
    elements['rf-lesen'].onclick();
    assert.deepEqual(gesprochen, ['Probe']);

    // Mehrere gleich gute Treffer: Auswahl mit Ordner und Tag.
    suchen = [{ treffer: [T(1, true, 'A.pdf'), T(2, true, 'B.pdf')], laeuft: false }];
    window.readfreeSuchen('P', false);
    await ruhe();
    assert.equal(status(), 'PDF auswählen');
    assert.deepEqual(elements['rf-treffer'].kinder.map(b => [b.textContent, b.kinder[0].textContent]),
        [['A.pdf', 'Wohnung · 05.05.2026'], ['B.pdf', 'Wohnung · 05.05.2026']]);

    // „und lies es vor“: von selbst, aber nicht mitten im Gespräch.
    for (const [imGespraech, anzahl] of [[false, 1], [true, 0]]) {
        gesprochen = [];
        window.liveVoiceClient = { isCallActive: imGespraech };
        suchen = [{ treffer: [T(8, true)], laeuft: false }];
        window.readfreeSuchen('Probe', true);
        await ruhe();
        assert.equal(gesprochen.length, anzahl);
    }
    suchen = [{ treffer: [], laeuft: false }];
    window.readfreeSuchen('Nichts', false);
    await ruhe();
    assert.equal(status(), 'Kein passendes PDF in der Cloud gefunden.');
    suchen = [{ treffer: [T(13, true)], laeuft: false }];
    window.readfreeSuchen('Gesperrt', false);
    await ruhe();
    assert.equal(status(), 'Mit Passwort geschützt.');
})().catch(e => { console.error(e); process.exit(1); });
