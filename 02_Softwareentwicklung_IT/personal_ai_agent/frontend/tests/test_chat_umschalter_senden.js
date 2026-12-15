// test_chat_umschalter_senden.js — Regression zu Issue #356 (Befund Sebastian 10.12.2026):
// „Nach Hin-/Herschalten (conv_code <-> conv_main) und einer Nachricht im normalen
// Chat verschwindet die Nachricht und wird nicht bearbeitet."
//
// Ursache: Ein noch laufender Verlaufs-Ladevorgang (zeigeGespraech vom Umschalten)
// leerte die Leiste NACH dem lokalen Push der neuen Nachricht und riss der
// Antwort die Blase unter den Füßen weg. Fix: Das Senden überholt den
// Ladevorgang über die vorhandene Token-Mechanik (_gespraechToken++).
//
// Aufruf (aus dem frontend-Ordner):  node tests/test_chat_umschalter_senden.js app.js
const fs = require('fs');
const path = require('path');

const pfadJs = process.argv[2] || path.join(__dirname, '..', 'app.js');
const app = fs.readFileSync(pfadJs, 'utf8');

let fehler = 0;
function pruefe(name, bedingung, detail) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.log('  FEHL ' + name + (detail ? '  -> ' + detail : '')); }
}
function extractFn(quelle, name) {
    const i = quelle.indexOf('function ' + name + '(');
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    let tiefe = 0, k = quelle.indexOf('{', i);
    for (; k < quelle.length; k++) {
        if (quelle[k] === '{') tiefe++;
        else if (quelle[k] === '}') { tiefe--; if (tiefe === 0) { k++; break; } }
    }
    return quelle.slice(i, k);
}

console.log('\n1) Senden überholt einen laufenden Verlaufs-Ladevorgang (#356)');
{
    const body = extractFn(app, 'sendMessage');
    const posBump = body.indexOf('_gespraechToken++');
    const posPush = body.indexOf("addMessage(text, 'user')");
    pruefe('sendMessage hebt den Verlaufs-Token an (Senden überholt das Laden)', posBump !== -1);
    pruefe('der Token-Anstieg steht VOR dem lokalen Push der User-Blase',
        posBump !== -1 && posPush !== -1 && posBump < posPush);
    pruefe('der Token-Anstieg steht NACH dem Merken von _sendChatId',
        posBump !== -1 && body.indexOf('_sendChatId = state.conversationId') !== -1
        && body.indexOf('_sendChatId = state.conversationId') < posBump);
}

console.log('\n2) Verlaufs-Laden prüft den Token (Bestandsmechanik bleibt)');
{
    const body = extractFn(app, 'zeigeGespraech');
    const anzahl = (body.match(/token !== _gespraechToken/g) || []).length;
    pruefe('zeigeGespraech fordert einen eigenen Token an (const token = ++_gespraechToken)',
        body.includes('const token = ++_gespraechToken;'));
    pruefe('nach fetch UND nach json wird gegen den aktuellen Token geprüft',
        anzahl >= 2, 'gefunden: ' + anzahl);
    pruefe('überholte Ladevorgänge brechen ab, ohne die Anzeige zu bauen',
        body.includes("return 'ueberholt'"));
}

console.log('\n3) Umschalter bleibt vollständig (Kontext)');
{
    const body = extractFn(app, 'chatWechseln');
    pruefe('setzt die Chat-Kennung', body.includes('state.conversationId = g'));
    pruefe('merkt sie dauerhaft (localStorage)', body.includes("localStorage.setItem('conversation_id', g)"));
    pruefe('lädt den Verlauf des Ziel-Chats', body.includes('zeigeGespraech(g)'));
}

console.log('\n4) Token-Deklaration ist eindeutig');
{
    const anzahl = (app.match(/let _gespraechToken = 0;/g) || []).length;
    pruefe('genau EINE Deklaration von _gespraechToken', anzahl === 1, 'gefunden: ' + anzahl);
}

if (fehler) {
    console.log('\n' + fehler + ' Prüfung(en) FEHLGESCHLAGEN');
    process.exit(1);
}
console.log('\nAlle Prüfungen OK');
