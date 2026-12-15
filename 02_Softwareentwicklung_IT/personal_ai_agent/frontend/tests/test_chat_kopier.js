// test_chat_kopier.js — Kopier-Knopf unter jeder Nachricht (Wunsch 12.11.2026).
// Prüft die gemeinsame Kopier-Funktion (Clipboard-Pfad + execCommand-Rückfall)
// und die Verdrahtung in addMessage/Menü.
// Aufruf (aus dem frontend-Ordner):  node tests/test_chat_kopier.js app.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'app.js');
const ordner = path.dirname(path.resolve(pfadJs));
const src = fs.readFileSync(pfadJs, 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}
function extractFn(name) {
    const i = src.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') tiefe++;
        else if (src[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return src.slice(i, k);
}
const kopierFn = new Function(extractFn('kopiereText') + '; return kopiereText;')();

async function teil1_clipboard() {
    console.log('\n1) kopiereText — Clipboard-Pfad');
    let kopiert = null;
    const originalNavi = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
    Object.defineProperty(globalThis, 'navigator', {
        configurable: true,
        value: { clipboard: { writeText: (t) => { kopiert = t; return Promise.resolve(); } } },
    });
    await kopierFn('Hallo Welt');
    pruefe('nutzt navigator.clipboard.writeText mit dem Text', kopiert === 'Hallo Welt');
    if (originalNavi) Object.defineProperty(globalThis, 'navigator', originalNavi);
    else delete globalThis.navigator;
}

async function teil2_rueckfall() {
    console.log('\n2) kopiereText — Rückfall ohne Clipboard-API');
    const spuren = { cmd: null, selektiert: false, angehaengt: false, entfernt: false, wert: null };
    Object.defineProperty(globalThis, 'navigator', { configurable: true, value: {} });
    const altesDocument = Object.getOwnPropertyDescriptor(globalThis, 'document');
    Object.defineProperty(globalThis, 'document', {
        configurable: true,
        value: {
            createElement: () => ({
                style: {},
                set value(v) { spuren.wert = v; },
                select: () => { spuren.selektiert = true; },
                remove: () => { spuren.entfernt = true; },
            }),
            body: { appendChild: () => { spuren.angehaengt = true; } },
            execCommand: (c) => { spuren.cmd = c; return true; },
        },
    });
    await kopierFn('Fallback-Text');
    pruefe('Textfläche mit Text angelegt und angehängt', spuren.wert === 'Fallback-Text' && spuren.angehaengt);
    pruefe('selektiert und execCommand(copy) gerufen', spuren.selektiert && spuren.cmd === 'copy');
    pruefe('Textfläche wieder entfernt', spuren.entfernt);
    if (altesDocument) Object.defineProperty(globalThis, 'document', altesDocument);
    else delete globalThis.document;
    delete globalThis.navigator;
}

function teil3_verdrahtung() {
    console.log('\n3) Verdrahtung (jede Blase + Menü)');
    const addBody = extractFn('addMessage');
    pruefe('addMessage baut den Kopier-Knopf', addBody.includes('📋 Kopieren') && addBody.includes('kopBtn'));
    pruefe('Kopier-Knopf kopiert den Blasentext', addBody.includes('kontextTextAusBlase(div)'));
    pruefe('gemeinsamer Kopierweg im Knopf', addBody.includes('kopiereText(text)'));
    pruefe('Knopf-Zeile mit Antworten-Knopf zusammen', addBody.includes('knopfZeile.appendChild(antBtn)') && addBody.includes('knopfZeile.appendChild(kopBtn)'));
    pruefe('Erfolgs-/Fehl-Rückmeldung am Knopf', addBody.includes("'✓ Kopiert'") && addBody.includes('fehlgeschlagen'));
    pruefe('Menü nutzt denselben Weg', src.includes('kopiereText(kontextZielText)'));
    const execStellen = (src.match(/document\.execCommand/g) || []).length;
    pruefe('nur EINE execCommand-Stelle (DRY)', execStellen === 1, 'gefunden: ' + execStellen);
}

Promise.resolve()
    .then(teil1_clipboard)
    .then(teil2_rueckfall)
    .then(teil3_verdrahtung)
    .then(() => {
        console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
        process.exit(fehler ? 1 : 0);
    })
    .catch((e) => { console.error('Testabbruch:', e && e.message); process.exit(1); });
