/**
 * Synthetischer Frontend-Test für Issue #563:
 * „Doppelte Gesichter prüfen“ in gruppen_quiz.js und Schnellwechsel/-tausch in app.js.
 *
 * Aufruf: node frontend/tests/test_doppelte_gesichter.js
 */
'use strict';

const fs = require('fs');
const path = require('path');

let fehler = 0;
function pruefe(ok, text) {
    if (ok) {
        console.log('  OK  ', text);
    } else {
        console.error('  FEHL', text);
        fehler++;
    }
}

const frontDir = path.resolve(__dirname, '..');
const htmlSrc = fs.readFileSync(path.join(frontDir, 'index.html'), 'utf8');
const appSrc = fs.readFileSync(path.join(frontDir, 'app.js'), 'utf8');
const quizSrc = fs.readFileSync(path.join(frontDir, 'gruppen_quiz.js'), 'utf8');

console.log('1) Struktur, Datenschutz & Cache-Versionen (#563)');
{
    const appVer = /app\.js\?v=(\d{8}[A-Z])/.exec(htmlSrc);
    const quizVer = /gruppen_quiz\.js\?v=(\d{8}[A-Z])/.exec(htmlSrc);
    pruefe(!!appVer && appVer[1] >= '20261227A', 'app.js Cache-Version >= 20261227A');
    pruefe(!!quizVer && quizVer[1] >= '20261227A', 'gruppen_quiz.js Cache-Version >= 20261227A');
    pruefe(quizSrc.includes("'/api/gruppen/doppelte-gesichter'"), 'gruppen_quiz.js ruft POST /api/gruppen/doppelte-gesichter auf');
    pruefe(quizSrc.includes('Doppelte Gesichter prüfen'), 'Prüfknopf „Doppelte Gesichter prüfen“ vorhanden');
    const dpMatch = quizSrc.match(/function doppeltePruefen\(box, name\) \{[\s\S]*?\n    \}/);
    pruefe(!!dpMatch, 'doppeltePruefen() in gruppen_quiz.js gefunden');
    pruefe(!!dpMatch && !dpMatch[0].includes('innerHTML'), 'doppeltePruefen() bleibt frei von innerHTML');
    pruefe(quizSrc.includes('wechselPaar: wechselPaar.slice()'), 'vollbildOeffnen reicht wechselPaar als Kopie durch');
}

console.log('\n2) wechselPlan()-Logik (Wechsel, eindeutiger Tausch, Schutz bei Mehrdeutigkeit)');
{
    const m = appSrc.match(/function wechselPlan\(\) \{[\s\S]*?\n                    \}/);
    pruefe(!!m, 'wechselPlan() in app.js gefunden');

    function evalPlan(personen, sel, paar) {
        const fn = new Function('_quizEditor', 'sel', 'paar', `${m[0]}; return wechselPlan();`);
        return fn({ fileid: '42', personen }, sel, paar);
    }

    // Doppeltes Gesicht derselben Person -> einfacher Wechsel auf die zweite Person
    const p1 = evalPlan(['Person A', 'Person A'], 0, ['Person A', 'Person B']);
    pruefe(p1 && p1.aktuell === 'Person A' && p1.ziel === 'Person B' && p1.andere === -1,
        'Doppelte Person auf Foto: einfacher Wechsel (andere === -1)');

    // Vertauschtes Paar (jeweils genau einmal) -> atomarer Tausch beider Rahmen
    const p2 = evalPlan(['Person A', 'Person B'], 0, ['Person A', 'Person B']);
    pruefe(p2 && p2.aktuell === 'Person A' && p2.ziel === 'Person B' && p2.andere === 1,
        'Eindeutiges Paar: Tausch-Plan kennt beide Rahmen (sel=0, andere=1)');

    // Rückrichtung genauso möglich
    const p3 = evalPlan(['Person A', 'Person B'], 1, ['Person A', 'Person B']);
    pruefe(p3 && p3.aktuell === 'Person B' && p3.ziel === 'Person A' && p3.andere === 0,
        'Rückrichtung: Tausch-Plan funktioniert auch von Person B zu Person A');

    // Mehrdeutig (Person A zweimal, Person B einmal) -> kein blinder Tausch
    const p4 = evalPlan(['Person A', 'Person A', 'Person B'], 0, ['Person A', 'Person B']);
    pruefe(p4 === null, 'Mehrdeutige Zuordnung: kein blinder Tausch (null)');

    // Klick-Handler ruft rahmenPersonSetzen fuer beide Rahmen auf und fordert Speichern an
    pruefe(
        appSrc.includes('if (plan.andere >= 0) rahmenPersonSetzen(_quizEditor, plan.andere, plan.aktuell);') &&
        appSrc.includes('rahmenPersonSetzen(_quizEditor, sel, plan.ziel);'),
        'Klick-Handler merkt beim Tausch beide Namen über rahmenPersonSetzen vor'
    );
}

if (fehler > 0) {
    console.error(`\nFEHLER: ${fehler}`);
    process.exit(1);
}
console.log('\nalle Prüfungen grün');
process.exit(0);
