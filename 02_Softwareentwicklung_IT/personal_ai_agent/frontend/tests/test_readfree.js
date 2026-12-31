// readFREE im Browser: Befehl, Suche in der ganzen Cloud, Vorlesen (Issues #726, #849). Erfundene Namen, kein Netz.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = {};
const node = () => ({ kinder: [], append(k) { this.kinder.push(k); }, replaceChildren() { this.kinder = []; }, querySelector() {},
    classList: { add() {} }, scrollIntoView() {} });
const document = { getElementById: id => elements[id] ??= node(), createElement: node };
const window = {};
let calls = [], suchen = [], befehl = {}, tab, gesprochen = [], aendern = {};
const PDF = { abschnitte: [{ text: 'Probe', id: 'aa', seite: 1 }] };
const T = (fileid, genau, name = 'P.pdf') => ({ fileid, genau, name, ordner: 'Wohnung', datum: '2026-05-05' });
const fetch = async (url, opt) => {
    const daten = JSON.parse(opt.body);
    calls.push([url, daten]);
    if (daten.fileid === 14) return { ok: false, status: 422, json: async () => ({ detail: 'Kein lesbarer Text im PDF, vermutlich ein Scan.' }) };
    if (url.includes('/aendern/')) return { ok: aendern.ok !== false, json: async () => aendern };
    if (daten.fileid === 13) return { ok: false, status: 422, json: async () => ({ detail: 'Mit Passwort geschützt.' }) };
    return { ok: true, json: async () => url.endsWith('befehl') ? befehl : url.endsWith('suche') ? suchen.shift() : PDF };
};
vm.runInNewContext(fs.readFileSync(__dirname + '/../readfree.js', 'utf8'),
    { document, window, fetch, appAktiviereTab: id => tab = id, setTimeout: f => setImmediate(f), clearTimeout: clearImmediate, SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } } });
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
    const stimmen = [{ localService: false, lang: 'de-DE' }];
    const gesprochenImBrowser = [];
    const motor = window.speechSynthesis = Object.assign(new EventTarget(), {
        getVoices: () => stimmen, cancel() {}, speak: s => gesprochenImBrowser.push(s)
    });
    elements['rf-lesen'].onclick();
    await ruhe();
    assert.match(status(), /Keine lokale Stimme/);
    elements['rf-lesen'].onclick();
    elements['rf-stopp'].onclick();
    stimmen.push({ localService: true, lang: 'de-DE' });
    motor.dispatchEvent(new Event('voiceschanged'));
    assert.equal(gesprochenImBrowser.length, 0);
    stimmen.pop();
    elements['rf-lesen'].onclick();
    stimmen.push({ localService: true, lang: 'de-DE' });
    motor.dispatchEvent(new Event('voiceschanged'));
    motor.dispatchEvent(new Event('voiceschanged'));
    await ruhe();
    assert.equal(gesprochenImBrowser.length, 1);
    assert.equal(gesprochenImBrowser[0].voice, stimmen[1]);
    elements['rf-stopp'].onclick();
    delete window.speechSynthesis;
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
    assert.equal(window.readfreeAendern('Lösche Seite 1'), false);        // kein Cloud-PDF offen
    assert.equal(elements['rf-aendern'].hidden, true);

    // Ändern (#851): erst Vorschau, gespeichert nur über den Knopf, danach öffnet sich die neue Fassung.
    suchen = [{ treffer: [T(8, true)], laeuft: false }];
    window.readfreeSuchen('Probe', false);
    await ruhe();
    assert.equal(elements['rf-aendern'].hidden, false);
    calls = [];
    befehl = { aktion: 'pdf_aendern', parameter: { satz: 'Lösche Seite 1' } };
    aendern = { schritte: ['Seite 1: weggelassen'], folge: [[2, 0]], vorher: 2, hinweise: ['Hinweis'], pruefsumme: 'ab' };
    assert.equal(await window.readfreeBefehl('Lösche Seite 1'), true);
    await ruhe();
    const texte = () => elements['rf-vorschau'].kinder.map(k => k.textContent);
    assert.deepEqual(texte(), ['Seite 1: weggelassen', 'Weg fällt Seite 1: „Probe“', 'Neue Fassung: 1 statt 2 Seiten. Reihenfolge: 2', 'Hinweis',
        'Neue Fassung speichern', 'Verwerfen']);
    assert.ok(!calls.some(c => c[0].endsWith('speichern')));
    const [ja, nein] = elements['rf-vorschau'].kinder.slice(-2);
    nein.onclick();
    assert.equal(elements['rf-vorschau'].hidden, true);
    assert.ok(!calls.some(c => c[0].endsWith('speichern')));
    window.readfreeAendern('Lösche Seite 1');
    await ruhe();
    aendern = { name: 'P (geändert).pdf', fileid: 21 };
    const speichern = elements['rf-vorschau'].kinder.at(-2);
    speichern.onclick();
    speichern.onclick();                                                 // doppelt getippt speichert einmal
    elements['rf-vorschau'].kinder.at(-1).onclick();                     // Verwerfen gilt beim Speichern nicht mehr
    assert.match(status(), /Speichere/);
    await ruhe();
    const gesendet = calls.filter(c => c[0].endsWith('speichern'));
    assert.deepEqual(gesendet, [['/api/readfree/aendern/speichern', { fileid: 8, satz: 'Lösche Seite 1', pruefsumme: 'ab' }]]);
    assert.deepEqual(calls.at(-1), ['/api/readfree/cloud', { fileid: 21 }]);
    assert.match(status(), /Original ist unverändert/);
    aendern = { schritte: ['Notiz auf Seite 1: „Prüfen“'], folge: [[1, 0]], vorher: 1, nachher: 1, hinweise: [], pruefsumme: 'ab' };
    window.readfreeAendern('Notiz auf Seite 1: Prüfen');
    await ruhe();
    assert.deepEqual(texte(), ['Notiz auf Seite 1: „Prüfen“', 'Neue Fassung speichern', 'Verwerfen']);
    aendern = { ...aendern, schritte: ['Angefügt'], nachher: 3 };
    window.readfreeAendern('Häng das PDF Probe an');
    await ruhe();
    assert.equal(texte()[1], 'Neue Fassung: 3 statt 1 Seiten.');
    calls = [];
    aendern = { ok: false, detail: 'Dieses Feld gibt es nicht.' };
    for (const satz of ['Trag im Feld Geheimzahl 1234', 'Kreuze das da', 'Orbi, kreuze Newsletter an', 'Seite 1 Notiz erfunden']) {   // bleibt beim PDF, nie im Chat
        assert.equal(await window.readfreeBefehl(satz), true);
        await ruhe();
        assert.equal(status(), 'Dieses Feld gibt es nicht.');
    }
    assert.ok(calls.length === 4 && calls.every(c => c[0].endsWith('/aendern/vorschau')));
    aendern = { ok: false, detail: 'Das PDF hat nur 2 Seiten.' };
    window.readfreeAendern('Lösche Seite 9');
    await ruhe();
    assert.equal(status(), 'Das PDF hat nur 2 Seiten.');
    suchen = [{ treffer: [T(14, true)], laeuft: false }];
    window.readfreeSuchen('Scan', false);
    await ruhe();
    assert.match(status(), /Seiten ändern geht trotzdem/);
    assert.equal(elements['rf-aendern'].hidden, false);
})().catch(e => { console.error(e); process.exit(1); });
