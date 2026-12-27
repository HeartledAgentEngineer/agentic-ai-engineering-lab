// test_orbit_chat_sync.js — Orbi Chat MCP Sync (Issue #271): Deduplizierung, 2 Clients, kein conv_main, kein TTS.
// Aufruf: node tests/test_orbit_chat_sync.js
const fs = require('fs');
const path = require('path');

const frontendDir = path.join(__dirname, '..');
const appSrc = fs.readFileSync(path.join(frontendDir, 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(frontendDir, 'index.html'), 'utf8');

let fehler = 0;
function pruefe(bedingung, name) {
    if (bedingung) console.log('  OK   ' + name);
    else { fehler++; console.error('  FEHL ' + name); }
}

function extractFn(src, name) {
    const marker = 'function ' + name + '(';
    const i = src.indexOf(marker);
    if (i === -1) throw new Error('nicht gefunden: ' + name);
    const start = src.slice(Math.max(0, i - 6), i) === 'async ' ? i - 6 : i;
    let tiefe = 0;
    let k = src.indexOf('{', i);
    for (; k < src.length; k++) {
        if (src[k] === '{') tiefe++;
        else if (src[k] === '}') {
            tiefe--;
            if (tiefe === 0) { k++; break; }
        }
    }
    return src.slice(start, k);
}

console.log('\n1) orbitVerlaufZusammenfuehren — 2 Clients, Deduplizierung, Abbruch & Neustart');
{
    const fn = new Function(
        'const ORBIT_CHAT_ANZEIGE = 30;\n' +
        extractFn(appSrc, 'orbitVerlaufZusammenfuehren') +
        '\nreturn orbitVerlaufZusammenfuehren;'
    )();

    const basis = {
        eintraege: [
            { id: 'ep1-1-u', rolle: 'nutzer', text: 'Wie ist der Stand?', zeit: '10:00' },
            { id: 'ep1-1-o', rolle: 'orbi', text: 'Alles gruen.', zeit: '10:00' },
        ],
        weiter: 'ep1-1',
        neu_beginnen: false,
        vorhanden: ['ep1-1'],
    };
    const delta = {
        eintraege: [
            { id: 'ep1-1-o', rolle: 'orbi', text: 'Alles gruen.', zeit: '10:00' }, // Duplikat nach Reconnect
            { id: 'ep1-2-u', rolle: 'nutzer', text: 'Starte #271', zeit: '10:01' },
            { id: 'ep1-2-o', rolle: 'orbi', text: '', zeit: '10:01', nur_pc: true },
        ],
        weiter: 'ep1-2',
        neu_beginnen: false,
        vorhanden: ['ep1-1', 'ep1-2'],
    };

    const clientA1 = fn([], basis);
    const clientB1 = fn([], basis);
    const clientA2 = fn(clientA1.liste, delta);
    const clientB2 = fn(clientB1.liste, delta);

    pruefe(JSON.stringify(clientA2.liste) === JSON.stringify(clientB2.liste), 'Zwei Clients erhalten exakt identische Nachrichtenfolge');
    pruefe(clientA2.liste.length === 4, 'Keine Duplikate nach Reconnect (4 statt 5 Eintraege)');
    pruefe(clientA2.liste[3].text === 'Nur am PC sichtbar.', 'nur_pc-Eintraege werden sauber maskiert');

    const neustart = fn(clientA2.liste, {
        eintraege: [{ id: 'ep2-1-u', rolle: 'nutzer', text: 'Neu', zeit: '11:00' }],
        weiter: 'ep2-1',
        neu_beginnen: true,
        vorhanden: ['ep2-1'],
    });
    pruefe(neustart.liste.length === 1 && neustart.liste[0].id === 'ep2-1-u', 'neu_beginnen leert alten Verlauf nach PC-Neustart');
}

console.log('\n2) Sicherheits-, Entwurfs- & Trennungsregeln (#271)');
{
    const ladenSrc = extractFn(appSrc, 'orbitChatLaden');
    const sendenSrc = extractFn(appSrc, 'orbitChatSenden');

    pruefe(!ladenSrc.includes('conv_main'), 'orbitChatLaden hat keinen Rueckfall auf conv_main');
    pruefe(!sendenSrc.includes('conv_main') && !sendenSrc.includes('sendMessage('), 'orbitChatSenden nutzt nicht conv_main/sendMessage');
    pruefe(ladenSrc.includes('/api/voice/orbi-verlauf'), 'orbitChatLaden ruft das eigene Backend /api/voice/orbi-verlauf auf');
    pruefe(sendenSrc.includes('/api/voice/orbi-nachricht'), 'orbitChatSenden ruft das eigene Backend /api/voice/orbi-nachricht auf');
    pruefe(!ladenSrc.includes('speechSynthesis') && !ladenSrc.includes('vorlesen'), 'Kein automatisches Vorlesen beim Synchronisieren');
    pruefe(!ladenSrc.includes('ORBITDESK_PC_TOKEN') && !sendenSrc.includes('ORBITDESK_PC_TOKEN'), 'Keine PC-Schluessel im Frontend');
    pruefe(!ladenSrc.includes('innerHTML') && !sendenSrc.includes('innerHTML'), 'Kein innerHTML im Orbi-Chat');
    pruefe(sendenSrc.indexOf("eingabe.value = ''") > sendenSrc.indexOf("daten.status !== 'ok'"), 'Entwurf wird erst nach bestaetigtem Versand geleert');
    pruefe(html.includes('id="orbit-chat-status"') && html.includes('id="orbit-chat-neu"'), 'Statuszeile und Aktualisieren-Knopf im OrbitDesk-Tab vorhanden');
    const verMatch = html.match(/app\.js\?v=(\d{8}[A-Z])/);
    pruefe(!!(verMatch && verMatch[1] >= '20261227C'), 'app.js Cache-Stand >= 20261227C');
}

console.log(fehler ? `\n${fehler} FEHLER` : '\nAlle Prüfungen für Orbi Chat Sync (#271) bestanden.');
process.exit(fehler ? 1 : 0);
