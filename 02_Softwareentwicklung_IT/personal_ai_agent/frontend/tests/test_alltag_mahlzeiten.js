// test_alltag_mahlzeiten.js — Mahlzeiten-Ansicht im Alltag (12.11.2026):
// Liste der letzten Tage + manuelles Nachtragen (Zeit + Was) über /api/alltag/mahlzeit.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_mahlzeiten.js alltag.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'alltag.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'alltag.js'), 'utf8');
const seite = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Seite: der Abschnitt existiert');
{
    pruefe('Mahlzeiten-Abschnitt (Unterreiter im Alltag)', seite.includes('id="essen-mahlzeiten"') && seite.includes('id="alltag-panel-mahlzeiten"') && seite.includes('id="alltag-ur-mahlzeiten"'));
    pruefe('Liste', seite.includes('id="alltag-mahlzeiten-liste"'));
    pruefe('Zeitfeld', seite.includes('id="alltag-mahlzeit-zeit"') && seite.includes('type="time"'));
    pruefe('Was-Feld', seite.includes('id="alltag-mahlzeit-was"'));
    pruefe('Eintragen-Knopf', seite.includes('id="alltag-mahlzeit-speichern"'));
}

console.log('\n2) Logik: laden + nachtragen');
{
    pruefe('Liste laden aus /api/alltag/mahlzeiten (Tagesliste)', quelle.includes("'/api/alltag/mahlzeiten?bis=' + bis + '&tage=1'"));
    pruefe('leerer Zustand wird gesagt', quelle.includes('An diesem Tag nichts erfasst.'));
    pruefe('nachtragen ruft /api/alltag/mahlzeit', quelle.includes("'/api/alltag/mahlzeit'"));
    pruefe('Zeit und Was werden verlangt', quelle.includes("'Bitte Zeit und Was angeben.'"));
    pruefe('nach dem Eintragen wird neu geladen', /mahlzeitEintragen[\s\S]{0,1400}mahlzeitenLaden\(\)/.test(quelle));
    pruefe('Knopf ist verdrahtet (null-sicher)', quelle.includes("dran('alltag-mahlzeit-speichern', 'click', mahlzeitEintragen)"));
}

console.log('\n3) Seite: Auswertungs-Abschnitt (13.11.2026)');
{
    pruefe('Status-Zeile', seite.includes('id="essen-auswertung-status"'));
    pruefe('Wiederholungs-Liste', seite.includes('id="essen-wiederholungen"'));
    pruefe('Tages-Liste', seite.includes('id="essen-tage"'));
}

console.log('\n4) Logik: Auswertung laden und anzeigen');
{
    pruefe('Auswertung ruft /api/alltag/essen/auswertung', quelle.includes("_alltagHole('/api/alltag/essen/auswertung?tage=14')"));
    pruefe('Doppelte zusammengefuehrt (60 Minuten im Kommentar)', quelle.includes('innerhalb 60 Minuten'));
    pruefe('Status nennt die Summe', quelle.includes("'Letzte 14 Tage: '"));
    pruefe('Wiederholungen mit Anzahl', quelle.includes("'🔁 ' + w.text + ' — ' + w.anzahl"));
    pruefe('leerer Zustand wird gesagt', quelle.includes('Keine Mahlzeiten in den letzten 14 Tagen.'));
    pruefe('Unterreiter Mahlzeiten laedt Liste und Auswertung', /name === 'mahlzeiten'\) \{ try \{ mahlzeitenLaden\(\); auswertungLaden\(\); \}/.test(quelle));
}

console.log('\n5) Seite + Logik: Kalorienschätzer (13.11.2026)');
{
    pruefe('Kalorien-Knopf', seite.includes('id="essen-kalorien-knopf"'));
    pruefe('Kalorien-Status', seite.includes('id="essen-kalorien-status"'));
    pruefe('Kalorien-Tagesliste', seite.includes('id="essen-kalorien-tage"'));
    pruefe('ruft /api/alltag/essen/kalorien', quelle.includes("'/api/alltag/essen/kalorien?tage=14'"));
    pruefe('sagt ehrlich, wenn es nicht ging', quelle.includes("'Nicht geschätzt: '"));
    pruefe('nennt es eine Schätzung', quelle.includes('hinweis') && quelle.includes('kcal'));
    pruefe('Knopf ist verdrahtet (null-sicher)', quelle.includes("dran('essen-kalorien-knopf', 'click', kalorienSchaetzen)"));
}

console.log('\n6) Null-sichere Verdrahtung (13.11.2026, nach dem Leer-Bug)');
{
    pruefe('dran() existiert', quelle.includes('function dran(id, ereignis, funktion)'));
    pruefe('dran prueft auf null', /function dran\([\s\S]{0,220}if \(knoten\) knoten\.addEventListener/.test(quelle));
    pruefe('keine ungeschuetzten el(...).addEventListener mehr', !/el\('[a-z0-9-]+'\)\.addEventListener/.test(quelle));
}

console.log('\n7) Mahlzeiten tagesweise + anpassbar (15.11.2026)');
{
    pruefe('Tagesauswahl in der Seite', seite.includes('id="essen-tag-vor"') && seite.includes('id="essen-datum"') && seite.includes('id="essen-tag-weiter"'));
    pruefe('Tag wird geladen (bis= + tage=1)', quelle.includes("'/api/alltag/mahlzeiten?bis=' + bis + '&tage=1'"));
    pruefe('je Zeile Kalorien-Anzeige', quelle.includes("kcal.textContent = (m.kalorien === null"));
    pruefe('je Zeile 🎙 ✏️ 🗑', quelle.includes("mic.textContent = '🎙'") && quelle.includes("edit.textContent = '✏️'") && quelle.includes("weg.textContent = '🗑'"));
    pruefe('Ändern speichert neue Fassung (PATCH)', quelle.includes("method: 'PATCH'") && quelle.includes('felder.essen = was.value.trim()'));
    pruefe('Zeitänderung nutzt essen_zeit ohne von/bis zu kürzen (Issue #185)', quelle.includes('felder.essen_zeit = zeit.value') && !quelle.includes('ende.setMinutes(ende.getMinutes() + 30)'));
    pruefe('Kalorien aenderbar (0-5000)', quelle.includes('wert >= 0 && wert <= 5000'));
    pruefe('Zeit aenderbar mit Zeitzone', quelle.includes('function _isoMitZone(datum, zeit)'));
    pruefe('Loeschen ueber DELETE auf dem Eintrag', quelle.includes("method: 'DELETE'") && quelle.includes("'/api/alltag/eintrag/' + encodeURIComponent(m.kennung)"));
    pruefe('Sprache: /essen/anweisung', quelle.includes("'/api/alltag/essen/anweisung'"));
    pruefe('Automatik: /essen/schaetzen', quelle.includes("'/api/alltag/essen/schaetzen?tage=14'"));
    pruefe('Eintragen schickt das Tagesdatum', quelle.includes('datum: zustand.essenDatum || _heute()'));
    pruefe('Tagesknoepfe verdrahtet', quelle.includes("dran('essen-tag-vor', 'click'") && quelle.includes("dran('essen-tag-weiter', 'click'"));
    pruefe('Aufnahme kann einen eigenen Zweck', quelle.includes('aufnahmeStarten(ziel, feldKnopf, zweck)') && quelle.includes('if (a.zweck)'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
