// test_alltag_body_scroll.js — Das Alltag-Blatt muss scrollen können (12.11.2026):
// Befund am Gerät: Woche, Bericht und „Mahlzeiten nachtragen" lagen unter der
// Kante und waren NICHT erreichbar — .alltag-body wuchs als Flex-Kind mit dem
// Inhalt (min-height:auto) und scrollte nie. min-height:0 + flex:1 schaffen Abhilfe.
// Aufruf (aus dem frontend-Ordner):  node tests/test_alltag_body_scroll.js style.css
const fs = require('fs');
const path = require('path');
const quelle = fs.readFileSync(process.argv[2] || path.join(__dirname, '..', 'style.css'), 'utf8');

let fehler = 0;
function pruefe(name, bedingung) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name); }
}
function regel(css, selektor) {
    const i = css.indexOf(selektor + ' {');
    if (i === -1) return '';
    const j = css.indexOf('}', i);
    return css.slice(i, j);
}

console.log('\nAlltag-Blatt: Scrollbereich');
{
    const body = regel(quelle, '.alltag-body');
    pruefe('.alltag-body existiert', body.length > 0);
    pruefe('scrollt (overflow-y: auto)', body.includes('overflow-y: auto'));
    pruefe('darf als Flex-Kind schrumpfen (min-height: 0)', body.includes('min-height: 0'));
    pruefe('füllt das Blatt (flex: 1 1 auto)', body.includes('flex: 1 1 auto'));
    const panel = regel(quelle, '.alltag-panel');
    pruefe('Blatt bleibt höhenbegrenzt (max-height)', panel.includes('max-height'));
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen bestanden.');
process.exit(fehler ? 1 : 0);
