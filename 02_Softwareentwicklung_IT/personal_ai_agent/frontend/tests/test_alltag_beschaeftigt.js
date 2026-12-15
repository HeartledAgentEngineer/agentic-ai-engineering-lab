// test_alltag_beschaeftigt.js — Aufnahme meldet der App „beschäftigt" (15.11.2026):
// Solange aufgenommen wird, verschiebt die App den Mi-Fitness-Abgleich nach
// hinten — erst aufnehmen, der Abgleich kommt später. Null-sicher über die
// vorhandene Brücke window.HeyAgentAlltag.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_beschaeftigt.js alltag.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'alltag.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'alltag.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Melde-Helfer vorhanden und null-sicher');
{
    pruefe('meldeBeschaeftigt existiert', /function meldeBeschaeftigt\(an\)/.test(quelle));
    pruefe('ruft die Bruecke nur, wenn sie da ist', /typeof bruecke\.beschaeftigt === 'function'/.test(quelle));
    pruefe('in try/catch gekapselt', /function meldeBeschaeftigt[\s\S]{0,300}catch \(_\)/.test(quelle));
}

console.log('\n2) Aufnahme meldet an und ab');
{
    pruefe('Aufnahme-Start meldet true', /zustand\.aufnahme = Object\.assign\(offen[\s\S]{0,120}meldeBeschaeftigt\(true\)/.test(quelle));
    pruefe('Aufnahme-Ende meldet false (zentral)', /function aufnahmeFreigeben\(\) \{\s*meldeBeschaeftigt\(false\)/.test(quelle));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
