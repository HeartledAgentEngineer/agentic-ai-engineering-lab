// Antworten als Zitat und Text gezielt markieren (Issue #790). Aufruf: node frontend/tests/test_chat_zitat_auswahl.js
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const lies = (...teile) => fs.readFileSync(path.join(__dirname, '..', ...teile), 'utf8').replace(/\r\n/g, '\n');
const app = lies('app.js');
const html = lies('index.html');

function funktion(name) {
    const i = app.indexOf('function ' + name + '(');
    assert.ok(i >= 0, name + ' fehlt');
    return app.slice(i, app.indexOf('\n}\n', i) + 2);
}

// ── Zitat ───────────────────────────────────────────────────────────────
const trennen = vm.runInNewContext(`(${funktion('zitatTrennen')})`);
const python = lies('..', 'backend', 'app', 'router', 'chat.py');
const kopf = /kopf = "([^"]+)"/.exec(python)[1];                 // echter Text des Servers
assert.deepStrictEqual({ ...trennen(`Ja, genau.\n\n${kopf}\nErste Zeile\n[zweite]`) },
    { text: 'Ja, genau.', zitat: 'Erste Zeile\n[zweite]' });
assert.deepStrictEqual({ ...trennen('Ohne Zitat [x]\nweiter') }, { text: 'Ohne Zitat [x]\nweiter', zitat: '' });
assert.deepStrictEqual({ ...trennen(undefined) }, { text: '', zitat: '' });

const nimm = vm.runInNewContext(`let _antwortAuf = { text: 'Zitat' }; function clearAntwortAuf() { _antwortAuf = null; }
    ${funktion('nimmAntwortAuf')}; nimmAntwortAuf`);
assert.strictEqual(nimm(), 'Zitat');
assert.strictEqual(nimm(), '', 'ein Zitat gilt nur für eine Nachricht');

const blase = funktion('addMessage');
assert.ok(!/if \(zitatText\)/.test(blase), 'gestreamte Antworten starten leer und brauchen den Knopf trotzdem');
assert.ok(blase.includes('setzeAntwortAuf(role, kontextTextAusBlase(div)'), 'Text erst beim Antippen lesen');
assert.ok(blase.includes("kasten.textContent = zitat"), 'Zitat nie als HTML einsetzen');
assert.strictEqual(app.split('antwort_auf: zitat || undefined').length - 1, 2, 'Stream und Rückfallweg senden das Zitat');
assert.strictEqual(app.split('zitat: nimmAntwortAuf() }').length - 1, 2, 'wartende Nachrichten behalten ihr Zitat');

// ── Textauswahl ─────────────────────────────────────────────────────────
const el = (top) => {
    const klassen = new Set();
    return { klassen, top, getBoundingClientRect() { return { top: this.top, bottom: this.top + 50 }; },
        classList: { add: k => klassen.add(k), remove: k => klassen.delete(k) } };
};
const blasen = [el(-400), el(-100), el(100), el(200), el(900)];
const hoerer = {};
const liste = { children: blasen, contains: n => blasen.includes(n),
    querySelectorAll: () => blasen.filter(b => b.klassen.size) };
const chat = { getBoundingClientRect: () => ({ top: 0, bottom: 800 }), addEventListener: (n, f) => { hoerer[n] = f; } };
let auswahl = { isCollapsed: true };
vm.runInNewContext(lies('textauswahl.js'), {
    window: { getSelection: () => auswahl },
    document: { getElementById: id => ({ 'chat-container': chat, messages: liste })[id],
        addEventListener: (n, f) => { hoerer[n] = f; } },
});
const gesperrt = () => blasen.map(b => b.klassen.size);
hoerer.selectionchange();
assert.deepStrictEqual(gesperrt(), [0, 0, 0, 0, 0], 'ohne Auswahl bleibt alles markierbar');
auswahl = { isCollapsed: false, anchorNode: blasen[3], focusNode: blasen[3] };
hoerer.selectionchange();
assert.deepStrictEqual(gesperrt(), [1, 1, 0, 0, 1], 'nur Sichtbares ist markierbar');
blasen.forEach(b => { b.top += 150; });                           // hochgescrollt
hoerer.scroll();
auswahl = { ...auswahl, focusNode: 'Kopfzeile' };
hoerer.selectionchange();
assert.deepStrictEqual(gesperrt(), [1, 0, 0, 0, 1], 'was ins Bild rückt, kommt dazu');
blasen.forEach(b => { b.top += 5000; });
hoerer.scroll();
assert.deepStrictEqual(gesperrt(), [1, 0, 0, 0, 1], 'einmal Gesehenes bleibt markiert');
auswahl = { isCollapsed: true };
hoerer.selectionchange();
assert.deepStrictEqual(gesperrt(), [0, 0, 0, 0, 0], 'nach der Auswahl ist alles wie vorher');
assert.ok(/#messages > \.nicht-gesehen \* \{\s*-webkit-user-select: none;\s*user-select: none;/.test(lies('style.css')));
assert.ok(html.includes('src="textauswahl.js?v='));
assert.ok(lies('..', 'backend', 'app', 'sicherheit.py').includes('"textauswahl.js"'));

console.log('OK: Zitat und Textauswahl im Chat');
