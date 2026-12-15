// test_alltag_unterreiter.js — Unterreiter im Alltag (15.11.2026, Sebastians Wunsch):
// Normal (Tag + Woche) | Mahlzeiten | Schlaf. Der frühere Essen-Hauptreiter ist weg.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_unterreiter.js alltag.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'alltag.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'alltag.js'), 'utf8');
const seite = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');
const app = fs.readFileSync(path.join(ordner, 'app.js'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Seite: drei Unterreiter und drei Panels');
{
    pruefe('Unterreiter-Leiste', seite.includes('class="alltag-unterreiter"'));
    pruefe('Knopf Normal', seite.includes('id="alltag-ur-normal"'));
    pruefe('Knopf Mahlzeiten', seite.includes('id="alltag-ur-mahlzeiten"'));
    pruefe('Knopf Schlaf', seite.includes('id="alltag-ur-schlaf"'));
    pruefe('Panel Normal', seite.includes('id="alltag-panel-normal"'));
    pruefe('Panel Mahlzeiten', seite.includes('id="alltag-panel-mahlzeiten"'));
    pruefe('Panel Schlaf', seite.includes('id="alltag-panel-schlaf"'));
    pruefe('Tag + Woche sind im Normal-Panel (Normal-Kategorie)', seite.indexOf('id="alltag-tag-liste"') < seite.indexOf('id="alltag-panel-mahlzeiten"'));
}

console.log('\n2) Seite: der alte Essen-Hauptreiter ist weg');
{
    pruefe('kein tab-btn-essen mehr', !seite.includes('tab-btn-essen'));
    pruefe('kein essen-sheet mehr', !seite.includes('id="essen-sheet"'));
    pruefe('app.js kennt keinen essen-Tab mehr', !app.includes("'essen'"));
}

console.log('\n3) Logik: Umschalten, Laden, Verdrahtung');
{
    pruefe('unterreiterZeigen existiert', quelle.includes('function unterreiterZeigen(name)'));
    pruefe('schaltet Panels per hidden', /unterreiterZeigen[\s\S]{0,400}panel\.hidden = u !== name/.test(quelle));
    pruefe('Schlaf laedt /api/alltag/schlaf', quelle.includes("_alltagHole('/api/alltag/schlaf')"));
    pruefe('Schlaf nutzt die fertigen Zeilen (text)', quelle.includes("String(daten.text || '').split"));
    pruefe('leerer Zustand wird gesagt', quelle.includes('Noch keine Schlafdaten.'));
    pruefe('drei null-sichere Verdrahtungen', quelle.includes("dran('alltag-ur-normal', 'click'") && quelle.includes("dran('alltag-ur-mahlzeiten', 'click'") && quelle.includes("dran('alltag-ur-schlaf', 'click'"));
    pruefe('essenOeffnen öffnet Alltag + Mahlzeiten', /essenOeffnen = \(\) => \{ try \{ oeffnen\(false\); unterreiterZeigen\('mahlzeiten'\)/.test(quelle));
}

console.log('\n4) Übergeordneter Tag/Woche-Umschalter (15.11.2026)');
{
    pruefe('Umschalter in der Seite', seite.includes('id="alltag-ansicht-tag"') && seite.includes('id="alltag-ansicht-woche"'));
    pruefe('ansichtZeigen schaltet die Teile', /const teile = \[/.test(quelle) && quelle.includes("['alltag-tag', an]") && quelle.includes("['essen-auswertung', !an]") && quelle.includes("['alltag-schlaf-tag', an]"));
    pruefe('Woche nur im Woche-Modus', quelle.includes("(zustand.ansicht || 'tag') !== 'woche'"));
    pruefe('Umschalter verdrahtet', quelle.includes("dran('alltag-ansicht-tag', 'click', () => ansichtZeigen('tag'))") && quelle.includes("dran('alltag-ansicht-woche', 'click', () => ansichtZeigen('woche'))"));
}

console.log('\n5) Schlaf tagesweise mit Grafik (15.11.2026)');
{
    pruefe('Tagesleiste in der Seite', seite.includes('id="schlaf-tag-vor"') && seite.includes('id="schlaf-datum"') && seite.includes('id="schlaf-tag-weiter"'));
    pruefe('Tagesnacht laedt /api/alltag/tag', quelle.includes("'/api/alltag/tag?datum=' + datum"));
    pruefe('Grafik wird eingebaut', quelle.includes('karte.appendChild(alltagSchlafGrafik(b))'));
    pruefe('Phasen aufgedroeselt', quelle.includes("li.textContent = String(ph.beginn || '').slice(11, 16)"));
    pruefe('leerer Zustand ehrlich', quelle.includes('Für diesen Tag keine Schlafdaten.'));
    pruefe('Tagesknoepfe verdrahtet', quelle.includes("dran('schlaf-tag-vor', 'click'") && quelle.includes("dran('schlaf-tag-weiter', 'click'"));
    pruefe('Schlaf-Woche bleibt als Liste', seite.includes('id="alltag-schlaf-woche"') && quelle.includes("_alltagHole('/api/alltag/schlaf')"));
}

console.log('\n6) Bericht & Wochenbericht finden (15.11.2026)');
{
    pruefe('Bereich heißt Bericht & Wochenbericht', seite.includes('Bericht &amp; Wochenbericht'));
    pruefe('Hinweis erklaert 3/7 Tage + PDF/pCloud', seite.includes('3 Tage = Kurzbericht') && seite.includes('In die pCloud'));
    pruefe('Korrigieren springt in den Normal-Reiter (Tag)', /berichtVorschauSchliessen\(\);\s*\n\s*unterreiterZeigen\('normal'\);\s*\n\s*ansichtZeigen\('tag'\)/.test(quelle));
}

console.log('\n7) Aus dem Bericht zum Datensatz (15.11.2026)');
{
    pruefe('sprungAusfuehren existiert', quelle.includes('function sprungAusfuehren(sprung)'));
    pruefe('Whitelist tag/essen/schlaf + Datumsmuster', quelle.includes('(tag|essen|schlaf):') && quelle.includes('\\d{4}'));
    pruefe('Vorschau haengt den Klick-Handler an', quelle.includes("doc.addEventListener('click'") && quelle.includes("closest('[data-sprung]')"));
    pruefe('nur same-origin (contentDocument)', quelle.includes('rahmen.contentDocument'));
    pruefe('tag springt in den Tagesablauf', /teile\[0\] === 'tag'[\s\S]{0,160}zustand\.datum = teile\[1\]/.test(quelle));
    pruefe('essen springt in die Mahlzeiten', /zustand\.essenDatum = teile\[1\]/.test(quelle));
    pruefe('schlaf springt in den Schlaf-Reiter', /zustand\.schlafDatum = teile\[1\]/.test(quelle));
    pruefe('Bericht selbst bleibt skriptfrei (kein postMessage-Weg mehr)', !quelle.includes('hermesAlltagSprung'));
}

console.log('\n8) Schlaf manuell nachtragen, bearbeiten und löschen (Issue #184)');
{
    pruefe('Manuelles Schlaf-Formular in der Seite', seite.includes('id="alltag-schlaf-manuell"') && seite.includes('id="schlaf-manuell-von"') && seite.includes('id="schlaf-manuell-bis"'));
    pruefe('schlafManuellSpeichern existiert und ruft /api/alltag/schlaf/manuell', quelle.includes('async function schlafManuellSpeichern') && quelle.includes("'/api/alltag/schlaf/manuell'"));
    pruefe('Manuelles Formular verdrahtet', quelle.includes("dran('alltag-schlaf-manuell', 'submit', schlafManuellSpeichern)"));
    pruefe('Schlafkarte zeigt Bearbeiten & Löschen (PATCH/DELETE)', quelle.includes("'/api/alltag/schlaf/' + encodeURIComponent(kennung)") && quelle.includes("method: 'PATCH'") && quelle.includes("method: 'DELETE'") && quelle.includes('kennungen.length === 1'));
    pruefe('Kein innerHTML in alltag.js', !quelle.includes('innerHTML'));
}
console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
