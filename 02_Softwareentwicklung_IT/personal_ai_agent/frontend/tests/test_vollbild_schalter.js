// test_vollbild_schalter.js — Foto-Vollbild-Feinschliff (Wunsch Sebastian 12.11.2026):
// Kästen-Schalter, Beschreibungs-Schalter, schiebbarer Griff, wegklickbare
// Gesichts-Vergrößerung, Datum ohne Kollision. Struktur-Checks in app.js/style.css.
// Aufruf (aus dem frontend-Ordner):  node tests/test_vollbild_schalter.js app.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'app.js');
const ordner = path.dirname(path.resolve(pfadJs));
const app = fs.readFileSync(pfadJs, 'utf8');
const css = fs.readFileSync(path.join(ordner, 'style.css'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}
function extractFn(name) {
    const i = app.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = app.indexOf('{', i);
    for (; k < app.length; k++) {
        if (app[k] === '{') tiefe++;
        else if (app[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return app.slice(i, k);
}

console.log('\n1) Kästen-Schalter');
{
    const body = extractFn('zeigeBildVollbild');
    pruefe('Schalter existiert', body.includes('kaestenBtn') && body.includes('🟩 Kästen'));
    pruefe('schaltet die Anzeige-Klasse', body.includes("classList.toggle('kaesten-aus'"));
    pruefe('Rahmen tragen die Klasse', app.includes("re.className = 'vollbild-rahmen-box'"));
    pruefe('CSS blendet genau die Rahmen aus', css.includes('.kaesten-aus .vollbild-rahmen-box'));
    pruefe('Daten bleiben unberührt (nur display)', !/kaesten-aus[\s\S]{0,200}(bbox_norm_live\s*=)/.test(body));
}

console.log('\n2) Beschreibung: EIN Konzept (Kasten klappt sich selbst)');
{
    const body = extractFn('zeigeBildVollbild');
    pruefe('Kasten hat ▾/▸ zum Ein-/Ausklappen', body.includes('descKlappBtn') && body.includes("descBoxText.style.display = descOffen ? 'block' : 'none'"));
    pruefe('KEIN zweiter Beschreibungs-Knopf in der Leiste (Befund Abend)', !body.includes('leiste.appendChild(descBtn)'));
}

console.log('\n3) Griff (Leiste schiebbar)');
{
    const body = extractFn('zeigeBildVollbild');
    pruefe('Griff existiert', body.includes('griffEl') && body.includes('↕'));
    pruefe('Ziehen verschiebt die Leiste', body.includes('leiste.style.bottom = neu'));
    pruefe('Position bleibt gemerkt', body.includes("localStorage.setItem('vollbild_leiste_unten'") && body.includes("localStorage.getItem('vollbild_leiste_unten'"));
    pruefe('Gesten blockieren den Browser nicht (touch-action)', body.includes("touch-action:none;user-select:none"));
}

console.log('\n4) Gesichts-Vergrößerung wegklickbar');
{
    const body = extractFn('zeigeBildVollbild');
    pruefe('Flag vorhanden', body.includes('var ausschnittWeg = false'));
    pruefe('kleines ✕ auf der Vergrößerung', body.includes('ausX') && body.includes("ausX.textContent = '✕'"));
    pruefe('✕ versteckt sie', body.includes('ausschnittWeg = true'));
    pruefe('Anzeige respektiert das Wegklicken', body.includes('if (ausschnittWeg) { ausschnittBox.style.display'));
    pruefe('Kasten-Klick zeigt sie wieder', body.includes('ausschnittWeg = false; resync();'));
}

console.log('\n5) Datum ohne Kollision');
{
    const body = extractFn('zeigeBildVollbild');
    pruefe('Badge oben rechts, links vom ✕', body.includes('datumBadge') && body.includes('top:12px;right:60px'));
    pruefe('linke obere Ecke bleibt frei (Vergrößerung)', !body.includes("top:12px;left:16px"));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
