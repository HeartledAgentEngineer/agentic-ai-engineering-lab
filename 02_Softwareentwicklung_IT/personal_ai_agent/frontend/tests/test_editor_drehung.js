// Bild-Editor: Drehung gehoert zum Bild, und das gedrehte Bild sitzt unter seinen Rahmen.
// Befund 08.11.2026 (docs/changelog-2026-11-08-editor-drehung.md). Nur erfundene Werte.
//   Aufruf: node tests/test_editor_drehung.js app.js
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');

function extractFn(name) {
  const i = src.indexOf('function ' + name + '(');
  if (i === -1) throw new Error('nicht gefunden: ' + name);
  let depth = 0, k = src.indexOf('{', i);
  for (; k < src.length; k++) {
    if (src[k] === '{') depth++;
    else if (src[k] === '}') { depth--; if (depth === 0) { k++; break; } }
  }
  return src.slice(i, k);
}

for (const f of ['editorDrehFuerBild', 'editorBildStil', 'editorBildStilAnwenden']) eval(extractFn(f));

let fails = 0;
const ck = (name, ist, soll) => {
  if (JSON.stringify(ist) === JSON.stringify(soll)) console.log('  OK   ' + name);
  else { console.log('  FAIL ' + name + ': erwartet ' + JSON.stringify(soll) + ', war ' + JSON.stringify(ist)); fails++; }
};

console.log('\n1) Drehung gehoert zum Bild');
ck('anderes Bild beginnt ungedreht',
   editorDrehFuerBild({ dreh: 1, src: 'blob:a', fileid: '1' }, 'blob:b', '2'), 0);
ck('dasselbe Bild behaelt die Drehung',
   editorDrehFuerBild({ dreh: 3, src: 'blob:a', fileid: '1' }, 'blob:a', '1'), 3);
ck('dieselbe Kennung mit neuer Objekt-URL behaelt die Drehung',
   editorDrehFuerBild({ dreh: 2, src: 'blob:a', fileid: '1' }, 'blob:b', '1'), 2);
ck('ohne Kennung entscheidet die Bildquelle (gleich)',
   editorDrehFuerBild({ dreh: 1, src: 'data:x', fileid: '' }, 'data:x', undefined), 1);
ck('ohne Kennung entscheidet die Bildquelle (anders)',
   editorDrehFuerBild({ dreh: 1, src: 'data:x', fileid: '' }, 'data:y', undefined), 0);
ck('Kennung gegen alten Editor ohne Kennung und anderes Bild',
   editorDrehFuerBild({ dreh: 1, src: 'data:x', fileid: '' }, 'blob:b', '7'), 0);
ck('kein Editor -> 0', editorDrehFuerBild(null, 'x', '1'), 0);
ck('Editor ohne Quelle -> 0', editorDrehFuerBild({ dreh: 1 }, '', ''), 0);

console.log('\n2) Darstellung des gedrehten Bildes');
const ungedreht = editorBildStil(0);
ck('ungedreht: keine Sonderlage', [ungedreht.position, ungedreht.left, ungedreht.top, ungedreht.transform], ['', '', '', '']);
ck('ungedreht: normale Grenzen', [ungedreht.maxWidth, ungedreht.maxHeight], ['100vw', 'calc(100vh - 160px)']);
const v = editorBildStil(1);
ck('90 Grad: mittig in der Bildbox', [v.position, v.left, v.top], ['absolute', '50%', '50%']);
ck('90 Grad: erst zentrieren, dann drehen', v.transform, 'translate(-50%,-50%) rotate(90deg)');
ck('90 Grad: Grenzen vertauscht, Bild bleibt auf dem Schirm', [v.maxWidth, v.maxHeight], ['calc(100vh - 160px)', '100vw']);
const h = editorBildStil(2);
ck('180 Grad: Grenzen nicht vertauscht', [h.maxWidth, h.maxHeight], ['100vw', 'calc(100vh - 160px)']);
ck('180 Grad: Drehwinkel', h.transform, 'translate(-50%,-50%) rotate(180deg)');
ck('270 Grad: Grenzen vertauscht', editorBildStil(3).maxHeight, '100vw');
ck('Werte ausserhalb 0..3 werden eingerechnet', editorBildStil(5).transform, editorBildStil(1).transform);
ck('negative Werte werden eingerechnet', editorBildStil(-1).transform, editorBildStil(3).transform);
ck('kein Wert -> ungedreht', editorBildStil(undefined).transform, '');

console.log('\n3) Anwenden auf das Bild');
const bild = { style: {} };
editorBildStilAnwenden(bild, 1);
ck('setzt die gedrehte Darstellung', bild.style.transform, 'translate(-50%,-50%) rotate(90deg)');
editorBildStilAnwenden(bild, 0);
ck('zurueck auf ungedreht raeumt alles weg', [bild.style.position, bild.style.transform, bild.style.maxWidth], ['', '', '100vw']);

console.log('\n4) Der Editor benutzt beides');
ck('kein direktes rotate() mehr auf dem Editorbild', /big\.style\.transform\s*=/.test(src), false);
ck('zeigeBildVollbild prueft die Drehung beim Oeffnen', extractFn('zeigeBildVollbild').includes('editorDrehFuerBild('), true);

console.log('\n5) Griffe am gedrehten Bild: dieselbe Geste wie im Anzeigeraum');
for (const f of ['bboxClampen', 'bboxRotieren', 'bboxSkalieren', 'bboxDeltaDrehen', 'griffUmrechnen']) eval(extractFn(f));
const BILD_B = 1000, BILD_H = 700, RAHMEN = [200, 150, 120, 160];
const ZUG_X = 13, ZUG_Y = -9;
for (const n of [1, 2, 3]) {
  const anzB = n % 2 ? BILD_H : BILD_B, anzH = n % 2 ? BILD_B : BILD_H;
  for (const griff of ['tl', 'tr', 'br', 'bl', 't', 'r', 'b', 'l']) {
    const imAnzeigeraum = bboxSkalieren(bboxRotieren(RAHMEN, BILD_B, BILD_H, n), griff, ZUG_X, ZUG_Y, anzB, anzH);
    const soll = bboxRotieren(imAnzeigeraum, anzB, anzH, 4 - n);
    const d = bboxDeltaDrehen(ZUG_X, ZUG_Y, n);
    ck((n * 90) + ' Grad, Griff ' + griff,
       bboxSkalieren(RAHMEN, griffUmrechnen(griff, n), d[0], d[1], BILD_B, BILD_H), soll);
  }
}
ck('ungedreht bleibt der Griff derselbe', griffUmrechnen('tl', 0), 'tl');

console.log('\n  --> Fehler: ' + fails);
process.exit(fails ? 1 : 0);
