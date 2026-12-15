// test_anlassgruppen.js — Oberanlässe (15.11.2026, Sebastians Wunsch): Anlässe
// zusammenlegen, sie erscheinen als Unteranlässe, einzeln hinzufügen/entfernen.
// Prüft den Quelltext von erzaehlen.js und die Bausteine in index.html.
// Aufruf (aus dem frontend-Ordner):  node tests/test_anlassgruppen.js erzaehlen.js
const fs = require('fs');
const path = require('path');
const ordner = path.dirname(path.resolve(process.argv[2] || path.join(__dirname, '..', 'erzaehlen.js')));
const quelle = fs.readFileSync(process.argv[2] || path.join(ordner, 'erzaehlen.js'), 'utf8');
const stil = fs.readFileSync(path.join(ordner, 'style.css'), 'utf8');
const seite = fs.readFileSync(path.join(ordner, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}

console.log('\n1) Seite: Sektion und Auswahl-Leiste stehen vor der Liste');
{
    pruefe('Gruppen-Sektion vorhanden', /id="erzaehl-gruppen"/.test(seite));
    pruefe('Auswahl-Leiste vorhanden', /id="erzaehl-gruppen-auswahl"( hidden)?/.test(seite) && seite.includes('erzaehl-gruppen-auswahl-text') && seite.includes('erzaehl-gruppen-auswahl-knoepfe'));
    pruefe('Leiste liegt vor der Anlassliste', seite.indexOf('erzaehl-gruppen-auswahl') < seite.indexOf('id="erzaehl-liste"'));
}

console.log('\n2) Logik: zusammenlegen, kompakte Frontzeile, hinzufügen, entfernen');
{
    pruefe('Laden ueber /api/erzaehlen/anlassgruppen', /jsonHolen\('\/api\/erzaehlen\/anlassgruppen'\)/.test(quelle));
    pruefe('Speichern als POST an dieselbe Route', /fetch\('\/api\/erzaehlen\/anlassgruppen',\s*\{\s*method: 'POST'/.test(quelle));
    pruefe('Auswahl-Modus leitet Klicks um', /if \(auswahl\) \{ auswahlUmschalten\(ereignis\.kennung\); return; \}/.test(quelle));
    pruefe('Neuen Oberanlass anlegen (Titel verlangt)', /function gruppeNeuAnlegen\(\)[\s\S]{0,1500}gruppeSenden\(\{ titel: titel, kennungen: auswahl\.kennungen\.slice\(\) \}/.test(quelle));
    pruefe('Hinzufuegen fuehrt Kennungen zusammen (ohne Doppelte)', /function gruppeHinzufuegen\(\)[\s\S]{0,600}if \(alle\.indexOf\(k\) < 0\) alle\.push\(k\)/.test(quelle));
    pruefe('Entfernen laesst den letzten Unteranlass drin', /function gruppeUnteranlassEntfernen[\s\S]{0,500}Der letzte Unteranlass bleibt drin/.test(quelle));
    pruefe('Kompakte Frontzeile (ohne Unteranlaesse) oeffnet Oberanlass-Ansicht',
        /function gruppenKarteBauen\(g\)[\s\S]{0,1800}erzaehl-row erzaehl-gruppe-row[\s\S]{0,2500}oberanlassOeffnen\(g\.gruppe_id\)/.test(quelle));
    pruefe('Anzahl der Unteranlaesse sichtbar', /erzaehl-gruppe-anzahl/.test(quelle));
    pruefe('Ehrliche Rueckmeldung ueber meldungOben', /function meldungOben\(text\)/.test(quelle));
}

console.log('\n3) Projektregel: kein innerHTML im Oberanlass-Block');
{
    const anfang = quelle.indexOf('---- Oberanlässe (Anlassgruppen');
    const ende = quelle.indexOf('// ---- Ereignis / Diashow');
    const block = (anfang >= 0 && ende > anfang) ? quelle.slice(anfang, ende) : '';
    pruefe('Block gefunden', block.length > 1000);
    pruefe('kein innerHTML', !/innerHTML/.test(block));
    pruefe('baut mit createElement', /createElement/.test(block) && /createTextNode|textContent/.test(block));
}

console.log('\n5) Unsichtbare Sprung-Marker ausgenommen: Gruppe raus nimmt nichts weg');
console.log('\n6) Unteranlass verschieben (B5): verlustfrei in einen anderen Oberanlass');
{
    pruefe('Verschieben-Knopf je Unteranlass', /erzaehl-gruppe-verschieben-/.test(quelle));
    pruefe('Ziel-Auswahl zeigt die anderen Oberanlaesse', /function gruppenVerschiebenFormular[\s\S]{0,400}gruppenDaten\.filter\(\(x\) => x\.gruppe_id !== g\.gruppe_id\)/.test(quelle));
    pruefe('erst Ziel speichern, dann Quelle (beide neue Fassung)', /okZiel = await gruppeSenden\(\{ titel: ziel\.titel[\s\S]{0,400}okQuelle = await gruppeSenden\(\{ titel: quelle\.titel/.test(quelle));
    pruefe('letzter Unteranlass bleibt', /Der letzte Unteranlass bleibt im Oberanlass/.test(quelle));
    pruefe('ehrlicher Hinweis bei halbem Erfolg', /aber noch nicht entfernt/.test(quelle));
}

console.log('\n7) Aus dem Anlass heraus: zu einem anderen Anlass hinzufuegen');
{
    pruefe('Knopf in der Anlass-Steuerleiste (index.html)', /erzaehl-anlass-hinzu-btn/.test(seite));
    pruefe('Auswahl-Overlay vorhanden', /erzaehl-anlass-hinzu-wahl/.test(seite));
    pruefe('Oeffnen listet die anderen Anlaesse', /function anlassHinzuOeffnen\(\)[\s\S]{0,500}zustand\.ereignisse \|\| \[\]\)\.filter\(\(e\) => String\(e\.kennung\) !== String\(kennung\)\)/.test(quelle));
    pruefe('neuer Oberanlass traegt den Namen des Ziel-Anlasses', /gruppeSenden\(\{ titel: zielTitel, kennungen: \[zielKennung, quelle\] \}\)/.test(quelle));
    pruefe('vorhandener Oberanlass wird erweitert (ohne Doppelte)', /function anlassZuAnlassHinzufuegen[\s\S]{0,1800}if \(alle\.indexOf\(k\) < 0\) alle\.push\(k\)/.test(quelle));
    pruefe('schon zusammen wird erkannt', /Die beiden sind schon im selben Oberanlass/.test(quelle));
}

console.log('\n8) Rueckmeldung und Schutz (17.11.: "es passiert nichts" behoben)');
{
    pruefe('Meldung direkt ueber der Oberanlass-Sektion', /erzaehl-gruppen-meldung/.test(quelle));
    pruefe('Meldung auch in der Auswahl-Leiste', /function auswahlMeldung\(text\)/.test(quelle));
    pruefe('schon zusammen wird vor dem Senden erkannt', /Diese Anlässe sind schon zusammen/.test(quelle));
    pruefe('Auflösen-Knopf in der Oberanlass-Ansicht',
        /id="erzaehl-oberanlass-aufloesen-btn"/.test(seite) && /function gruppeAufloesen\(g\)/.test(quelle));
    pruefe('Erfolgsmeldung nennt den neuen Oberanlass', /Oberanlass „\$\{titel\}" angelegt — er steht jetzt oben in der Liste/.test(quelle));
}

console.log('\n9) Chronologische Unteranlaesse im Oberanlass (Paket 3B)');
{
    pruefe('Front-Sortierhelfer liest das Anlass-Datum', /function anlassDatumFuer\(kennung\)[\s\S]{0,300}treffer\.datum/.test(quelle));
    pruefe('Oberanlass-Vorschau laedt /anlassgruppen/.../vorschau?max_bilder=8',
        /anlassgruppen\/\$\{encodeURIComponent\(gruppeId\)\}\/vorschau\?max_bilder=\$\{VORSCHAU_MAX_BILDER\}/.test(quelle));
    pruefe('VORSCHAU_MAX_BILDER = 8 definiert', /const VORSCHAU_MAX_BILDER = 8;/.test(quelle));
}

console.log('\n10) Karten & Vorschauraster bleiben bedienbar: Titel einzeilig, Breite begrenzt');
{
    pruefe('Unteranlass-Titel mit Ellipsis (einzeilig)', /\.erzaehl-unteranlass-titel \{[^}]*text-overflow: ellipsis/.test(stil));
    pruefe('Titel duerfen schrumpfen (min-width: 0)', /\.erzaehl-unteranlass-titel-btn \{[^}]*min-width: 0/.test(stil));
    pruefe('Unteranlass-Karte begrenzt sich auf die Spaltenbreite', /\.erzaehl-unteranlass-karte \{[^}]*max-width: 100%/.test(stil));
    pruefe('Sektion ohne horizontales Überlaufen', /\.erzaehl-gruppen \{[^}]*overflow-x: hidden/.test(stil));
}

console.log('\n11) Ebene-Notizen & Anlassbeschreibung im Oberanlass');
{
    pruefe('Anlassgruppen-Zeichen im Kopf (🧩)', /erzaehl-gruppe-zeichen/.test(quelle) && /Anlassgruppe \(Oberanlass\)/.test(quelle));
    pruefe('Oberanlass-Zeile gestrichelt erkennbar', /\.erzaehl-gruppe-row \{[^}]*border-style: dashed/.test(stil));
    pruefe('Notiz der Ebene in der Oberanlass-Ansicht', /Notizen zum gesamten Oberanlass/.test(quelle));
    pruefe('Notiz speichert ueber die Gruppe (append-only)', /notiz: (?:feld\.value\.trim\(\)|kombiniert), gruppe_id: g\.gruppe_id/.test(quelle));
    pruefe('Oberanlass-Anlassbeschreibung-Container vorhanden', /id="erzaehl-oberanlass-geschichte"/.test(seite) && /function oberanlassGeschichteErstellen\(\)/.test(quelle));
    pruefe('Anlassbeschreibung ruft POST /geschichte auf', /\/anlassgruppen\/\$\{encodeURIComponent\(gid\)\}\/geschichte/.test(quelle));
}

console.log('\n12) Unteranlass-Vorschau (max. 8 Bilder) & direkter Bildsprung (Paket 3B)');
{
    pruefe('Vorschaubilder auf 8 je Unteranlass begrenzt', /vorschau_dateien\.slice\(0, VORSCHAU_MAX_BILDER\)/.test(quelle));
    pruefe('Ueberschrift oeffnet ganzen Unteranlass', /titelKnopf\.addEventListener\('click'[\s\S]{0,200}ereignisOeffnen\(u\.kennung/.test(quelle));
    pruefe('Klick auf Vorschaubild oeffnet direkt Einzelbild mit allen Bildern',
        /ereignisBildDirektOeffnen\(String\(u\.kennung\), idx, g\.gruppe_id\)/.test(quelle));
    pruefe('Rueckweg-Knoepfe zum Oberanlass vorhanden',
        /id="erzaehl-zurueck-zum-oberanlass"/.test(seite) && /id="erzaehl-einzel-zum-oberanlass"/.test(seite));
    pruefe('Kacheln laden lazy ueber die Warteschlange', /kachelLaden\(kachel\)/.test(quelle));
    pruefe('Vorschau-Raster-CSS vorhanden', /\.erzaehl-unteranlass-vorschau \{[^}]*display: grid/.test(stil));
}

console.log('\n14) Ausgeblendet heisst unsichtbar, die Liste bleibt bedienbar (19.11.)');
{
    // Fehler 19.11.2026: fünf Unteranlässe in einen Oberanlass gelegt — die
    // Kinder-Box hatte „display: flex" und hebelte damit ihr hidden-Attribut aus.
    // Gemessen: Box 495 px hoch obwohl hidden, die Anlassliste schrumpfte auf 14 px.
    const css = fs.readFileSync(path.join(ordner, 'style.css'), 'utf8');
    const anfang = quelle.indexOf('---- Oberanlässe (Anlassgruppen');
    const ende = quelle.indexOf('// ---- Ereignis / Diashow');
    const block = (anfang >= 0 && ende > anfang) ? quelle.slice(anfang, ende) : '';
    // Jede Variable im Block, deren hidden gesetzt wird, und ihre CSS-Klasse.
    const versteckt = new Set();
    for (const t of block.matchAll(/(\w+)\.hidden\s*=/g)) versteckt.add(t[1]);
    const klassen = [];
    for (const name of versteckt) {
        const k = block.match(new RegExp(name + "\\.className\\s*=\\s*'([\\w-]+)'"));
        if (k) klassen.push(k[1]);
        // Codex-Einwand 19.11.: Elemente, die per ID aus index.html geholt
        // werden (gruppenEl/el/getElementById) — ihre Klasse steht im HTML.
        for (const t of block.matchAll(new RegExp('\\b' + name + "\\s*=\\s*(?:gruppenEl|el|document\\.getElementById)\\('([\\w-]+)'\\)", 'g'))) {
            const tag = seite.match(new RegExp('id="' + t[1] + '"[^>]*class="([\\w-]+)'));
            if (tag && !klassen.includes(tag[1])) klassen.push(tag[1]);
        }
    }
    pruefe('Auswahl-Leiste (aus index.html) wird mitgeprueft', klassen.includes('erzaehl-gruppen-auswahl'));
    pruefe('Zu-Anlass-hinzufuegen-Auswahl (aus index.html) wird mitgeprueft', klassen.includes('erzaehl-anlass-hinzu-wahl'));
    klassen.forEach((klasse) => {
        const esc = klasse.replace(/-/g, '\\-');
        const hatDisplay = new RegExp('\\.' + esc + '\\s*\\{[^}]*display:\\s*(?!none)').test(css);
        const hatHidden = new RegExp('\\.' + esc + '\\[hidden\\][^{]*\\{\\s*display:\\s*none').test(css);
        pruefe(`CSS: [hidden] wirkt auf .${klasse}`, !hatDisplay || hatHidden);
    });
    const sektion = css.match(/\.erzaehl-gruppen\s*\{([^}]*)\}/);
    const regel = sektion ? sektion[1] : '';
    pruefe('Oberanlass-Sektion ist in der Hoehe begrenzt', /max-height:\s*\d/.test(regel));
    pruefe('Oberanlass-Sektion scrollt selbst statt die Liste zu verdraengen', /overflow-y:\s*auto/.test(regel));
    pruefe('Oberanlass-Sektion schrumpft nicht unter ihren Inhalt', /flex:\s*0 0 auto|flex-shrink:\s*0/.test(regel));
}

console.log('\n4) Tage im Oberanlass (B4): Datum, Titel, Erinnerung je Tag');
{
    pruefe('Tage-Sektion in der Oberanlass-Ansicht', /id="erzaehl-oberanlass-tage"/.test(seite));
    pruefe('deutsches Tagesdatum', /function tagDatumDeutsch\(datum\)/.test(quelle));
    pruefe('Erinnerung bearbeiten (antippen)', /function gruppenTagNotizEditieren\(g, tag, zeile, notizSpan\)/.test(quelle));
    pruefe('Tag anlegen mit Datum + Titel + Erinnerung', /erzaehl-tag-datum/.test(quelle) && /erzaehl-tag-titel/.test(quelle) && /erzaehl-tag-notiz/.test(quelle));
    pruefe('Speichern ueber die Tage-Liste (append-only)', /\(g\.kennungen \|\| \[\]\)\.slice\(\),\s*tage: tage, gruppe_id/.test(quelle));
    pruefe('Tag entfernen', /function gruppenTagEntfernen\(g, tag\)/.test(quelle));
}
{
    pruefe('Entfernen speichert neue Fassung statt zu loeschen', /gruppeSenden\(\{ titel: g\.titel, kennungen: rest, gruppe_id: g\.gruppe_id \}\)/.test(quelle));
}

console.log('\n13) Oberanlässe auf gleicher Ebene & Bereinigung (20.11.+22.11.2026, Sebastian)');
{
    pruefe('Test 1: gruppenDatumFuer und gruppenJahrFuer vorhanden', /function gruppenDatumFuer\(g\)[\s\S]{0,1200}function gruppenJahrFuer\(g\)/.test(quelle));
    pruefe('Test 2: ereignislisteZeichnen rendert Oberanlaesse in die Hauptliste', /function ereignislisteZeichnen\(\)[\s\S]{0,7000}liste\.appendChild\(gruppenKarteBauen\(item\.daten\)\)/.test(quelle));
    pruefe('Test 3: Unteranlaesse werden auf oberster Ebene ausgefiltert', /unteranlaesse = new Set\(gruppenDaten\.flatMap/.test(quelle) && /!unteranlaesse\.has\(e\.kennung\)/.test(quelle));
    pruefe('Test 4: oberanlassOeffnen nutzt veraltete-Anfragen-Schutz (oberanlassLauf)', /oberanlassLauf/.test(quelle) && /id="erzaehl-oberanlass"/.test(seite));
    pruefe('Test 5: Jahresfilter prueft String-Vergleich und Tage robust', /String\(gruppenJahrFuer\(g\)\) === filterJahr/.test(quelle) && /t && typeof t\.datum === 'string' && t\.datum\.startsWith\(filterJahr\)/.test(quelle));
    pruefe('Test 6: Suchfilter normalisiert beide Seiten (sucheNorm)', /sucheNorm = _erzaehlNormalisieren\(el\('erzaehl-suche'\)/.test(quelle) && /_erzaehlNormalisieren\(g\.titel\)\.includes\(sucheNorm\)/.test(quelle));
    pruefe('Test 7: Paginierungszustand und Blaetter-Knopf deterministisch in ereignislisteZeichnen', /function ereignislisteZeichnen[\s\S]{0,7000}erzaehlSeite\(zustand\.ereignisGesamt, ereignisGeladen, EREIGNIS_SEITE\)[\s\S]{0,800}erzaehl-mehr-knopf/.test(quelle));
    const vCss = /style\.css\?v=(\d{8}[A-Z])/.exec(seite);
    const vJs = /erzaehlen\.js\?v=(\d{8}[A-Z])/.exec(seite);
    pruefe('Test 8: Cache-Busting auf >= 20261121D in index.html', Boolean(vCss && vCss[1] >= '20261121D' && vJs && vJs[1] >= '20261121D'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
