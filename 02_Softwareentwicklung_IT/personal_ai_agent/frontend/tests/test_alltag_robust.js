// test_alltag_robust.js — Eintrag darf NIE still verloren gehen (12.11.2026):
// Sebastian machte morgens eine Sprachaufnahme, der Eintrag kam nicht an
// (Backend startete gerade neu) und war danach WEG. Jetzt: zwei Versuche,
// und scheitert es trotzdem, steht der Text im Feld.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_robust.js alltag.js
const fs = require('fs');
const path = require('path');
const quelle = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'alltag.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}
function extractFn(quelleText, name) {
    const i = quelleText.indexOf('async function ' + name + '(');
    const j = i === -1 ? quelleText.indexOf('function ' + name + '(') : i;
    if (j === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = quelleText.indexOf('{', j);
    for (; k < quelleText.length; k++) {
        if (quelleText[k] === '{') tiefe++;
        else if (quelleText[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return quelleText.slice(j, k);
}

console.log('\n1) Senden: ein automatischer Wiederhol-Versuch');
{
    const senden = extractFn(quelle, 'alltagSenden');
    pruefe('zwei Versuche', senden.includes('versuch < 2'));
    pruefe('kurze Pause vor dem zweiten Versuch', senden.includes('setTimeout(fertig, 2500)'));
}

console.log('\n2) Nicht angekommen: Text bleibt erhalten');
{
    const ei = extractFn(quelle, 'eintragen');
    pruefe('ohne Antwort geht der Text ins Feld zurück', ei.includes("feld.value = text.trim()"));
    pruefe('Textblock wird dabei sichtbar', ei.includes("el('alltag-text-block').hidden = false"));
    pruefe('klare Meldung statt still', ei.includes('dein Text steht im Textfeld, noch einmal senden'));
}

console.log('\n3) Leere Aufnahme wird gemeldet');
{
    pruefe('leere Aufnahme sagt Bescheid', quelle.includes('Aufnahme war leer — bitte noch einmal sprechen'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
