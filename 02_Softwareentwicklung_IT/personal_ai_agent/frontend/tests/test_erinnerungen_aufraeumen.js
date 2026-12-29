// Erinnerungen aufräumen (Issue #652). Alle Texte sind erfunden.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');
const code = fs.readFileSync(path.join(__dirname, '..', 'erinnerungen_aufraeumen.js'), 'utf8');

function bau(antworten) {
    const neu = () => ({
        kinder: [], hidden: false, textContent: '', horcher: {},
        addEventListener(e, f) { this.horcher[e] = f; },
        append(...k) { this.kinder.push(...k); },
        replaceChildren(...k) { this.kinder = k; },
    });
    const teile = { 'memory-aufraeumen': neu(), 'memory-list': neu(), 'memory-hint': neu(), 'gedaechtnis-btn': neu() };
    const rufe = [];
    vm.runInNewContext(code, {
        API_BASE: '', document: { getElementById: id => teile[id], createElement: neu },
        zeichneErinnerungen: async () => { teile['memory-hint'].textContent = 'Liste'; },
        fetch: async (url, o) => {
            rufe.push([url, o.body && JSON.parse(o.body)]);
            const a = antworten[url];
            return a ? { ok: true, json: async () => a } : { ok: false, status: 503 };
        },
    });
    const flaeche = teile['memory-aufraeumen'];
    return {
        rufe, liste: teile['memory-list'], hinweis: teile['memory-hint'], flaeche,
        tippe: text => flaeche.kinder.find(k => k.textContent === text).horcher.click(),
        oeffne: () => teile['gedaechtnis-btn'].horcher.click(),
        zeilen: () => flaeche.kinder.filter(k => k.className === 'memory-wahl'),
    };
}

test('nur angehakte Vorschläge kommen in den Papierkorb', async () => {
    const s = bau({
        '/api/memory/aufraeumen': { gesamt: 9, unbeurteilt: 0, vorschlaege: [
            { id: 'a', content: '<b>Heute Suppe</b>', grund: 'belanglos' }, { id: 'b', content: 'Mag Tee', grund: 'doppelt' }] },
        '/api/memory/papierkorb': { verschoben: 1 },
    });
    await s.tippe('Aufräumen vorschlagen');
    assert.equal(s.rufe.length, 1);                       // Vorschlag allein bewegt nichts
    assert.equal(s.liste.hidden, true);
    assert.match(s.zeilen()[0].kinder[1].textContent, /^<b>Heute Suppe<\/b> · wohl/);   // Text, kein HTML
    s.zeilen()[1].kinder[0].checked = false;
    await s.tippe('Angehakte in den Papierkorb');
    assert.deepEqual(s.rufe[1], ['/api/memory/papierkorb', { ids: ['a'] }]);
    assert.equal(s.liste.hidden, false);
    assert.match(s.hinweis.textContent, /^1 in den Papierkorb gelegt/);
});

test('aus dem Papierkorb zurückholen, zunächst nichts angehakt', async () => {
    const s = bau({
        '/api/memory/papierkorb': { eintraege: [{ id: 'x', content: 'Alter Eintrag' }] },
        '/api/memory/papierkorb/zurueck': { zurueckgeholt: 1 },
    });
    await s.tippe('Papierkorb');
    await s.tippe('Angehakte zurückholen');
    assert.equal(s.hinweis.textContent, 'Nichts angehakt.');
    s.zeilen()[0].kinder[0].checked = true;
    await s.tippe('Angehakte zurückholen');
    assert.deepEqual(s.rufe.at(-1), ['/api/memory/papierkorb/zurueck', { ids: ['x'] }]);
});

test('beim Öffnen steht da, was nachts aufgeräumt wurde', async () => {
    const s = bau({ '/api/memory/nacht': { tag: '2026-12-29', verschoben: 60, noch_offen: 12, unbeurteilt: 0 } });
    assert.equal(s.rufe.length, 0);
    await s.oeffne();
    assert.equal(s.flaeche.kinder.at(-1).textContent,
        'Selbst aufgeräumt am 29.12.2026: 60 in den Papierkorb gelegt. 12 folgen in der nächsten Nacht.');
    const beides = bau({ '/api/memory/nacht': { nachgedacht: { tag: '2026-12-29', gelernt: 3, abgeloest: 1, kosten_usd: 0.0042 } } });
    await beides.oeffne();
    assert.equal(beides.flaeche.kinder.at(-1).textContent,
        'Nachgedacht am 29.12.2026: 3 gelernt, 1 Überholtes abgelöst. Kosten: 0,42 US-Cent.');
    const leer = bau({ '/api/memory/nacht': { nachgedacht: {} } });
    await leer.oeffne();
    assert.equal(leer.flaeche.kinder.length, 2);
});

test('Fehler und unbeurteilte Einträge werden gesagt', async () => {
    const s = bau({});
    await s.tippe('Aufräumen vorschlagen');
    assert.match(s.hinweis.textContent, /nicht geklappt \(HTTP 503\)/);
    const t = bau({ '/api/memory/aufraeumen': { gesamt: 3, unbeurteilt: 3, vorschlaege: [] } });
    await t.tippe('Aufräumen vorschlagen');
    assert.match(t.hinweis.textContent, /3 konnte Orbi gerade nicht beurteilen/);
});
