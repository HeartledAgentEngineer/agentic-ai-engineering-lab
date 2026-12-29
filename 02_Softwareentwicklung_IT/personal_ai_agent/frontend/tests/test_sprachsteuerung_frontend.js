// test_sprachsteuerung_frontend.js — Tests fuer appSprachbefehlAusfuehren und LiveVoiceClient
// Node.js Testsuite

const assert = require('assert');
const fs = require('fs');
const path = require('path');

const appPath = path.resolve(__dirname, '../app.js');
const appSrc = fs.readFileSync(appPath, 'utf8');

let fehler = 0;
function pruefe(bed, msg, detail) {
    if (bed) {
        console.log('  OK   ' + msg);
    } else {
        console.log('  FEHL ' + msg + (detail ? ' -> ' + detail : ''));
        fehler++;
    }
}

async function main() {
console.log('\n1) Pruefung Quelltext: Sprachsteuerung & LiveVoiceClient in app.js vorhanden');
{
    pruefe(appSrc.includes('function appSprachbefehlAusfuehren'), 'appSprachbefehlAusfuehren existiert');
    pruefe(appSrc.includes('function appAktionAusfuehren'), 'appAktionAusfuehren existiert');
    pruefe(appSrc.includes('class LiveVoiceClient'), 'class LiveVoiceClient existiert');
    pruefe(appSrc.includes('window.appSprachbefehlAusfuehren = appSprachbefehlAusfuehren'), 'appSprachbefehlAusfuehren am window exportiert');
    pruefe(appSrc.includes('window.liveVoiceClient = new LiveVoiceClient()'), 'liveVoiceClient am window initialisiert');
}

console.log('\n2) Simulation & Ausfuehrung von App-Aktionen');
{
    // Minimales Fake-DOM fuer Aktions-Tests
    const clicks = [];
    const elements = {
        'erzaehlen-sheet': { hidden: true },
        'gruppen-sheet': { hidden: true },
        'model-sheet': { hidden: true },
        'message-input': { value: '', focus: () => clicks.push('focus-input') },
        'erzaehl-zurueck': { click: () => clicks.push('erzaehl-zurueck'), hidden: false },
        'erzaehl-weiter': { click: () => clicks.push('erzaehl-weiter'), hidden: false },
        'erzaehl-text': { value: 'Bestehende Notiz', focus: () => clicks.push('focus-text') },
        'erzaehl-ki-geschichte-btn': { click: () => clicks.push('ki-geschichte'), hidden: false },
        'gruppen-neu-vorsortieren-btn': { click: () => clicks.push('neu-vorsortieren'), hidden: false },
        'erzaehl-speichern-btn': { click: () => clicks.push('speichern'), hidden: false },
    };

    global.document = {
        getElementById: (id) => elements[id] || null,
        querySelectorAll: (sel) => {
            if (sel === '.erzaehl-ereignis') {
                return [{ click: () => clicks.push('event-0') }, { click: () => clicks.push('event-1') }];
            }
            if (sel === '.erzaehl-kachel') {
                return [{ click: () => clicks.push('bild-0') }, { click: () => clicks.push('bild-1') }];
            }
            return [];
        }
    };
    global.window = { appAktiviereTab: (t) => clicks.push('tab-' + t) };

    // Extrahiere appAktionAusfuehren
    const fnMatch = appSrc.match(/async function appAktionAusfuehren\([\s\S]*?\n\}/);
    pruefe(!!fnMatch, 'appAktionAusfuehren extrahiert');
    
    const appAktionAusfuehren = new Function(`
        ${fnMatch[0]}
        return appAktionAusfuehren;
    `)();

    // A. Quiz oeffnen
    clicks.length = 0;
    const resQuiz = await appAktionAusfuehren({ aktion: 'quiz_oeffnen' });
    pruefe(clicks.includes('tab-gruppen'), 'quiz_oeffnen öffnet den Gruppen-Tab');
    pruefe(resQuiz === true, 'quiz_oeffnen liefert true');

    // B. Erzaehlen oeffnen
    clicks.length = 0;
    const resErz = await appAktionAusfuehren({ aktion: 'erzaehlen_oeffnen' });
    pruefe(clicks.includes('tab-erzaehlen'), 'erzaehlen_oeffnen öffnet den Erzählen-Tab');
    pruefe(resErz === true, 'erzaehlen_oeffnen liefert true');

    // Erzählmodus oeffnen fuer bestehende blaettern- und notiz-Tests
    elements['erzaehlen-sheet'].hidden = false;

    // C. 3 Seiten vorwaerts blaettern (Sheet geoeffnet)
    clicks.length = 0;
    const resVor = await appAktionAusfuehren({ aktion: 'blaettern', parameter: { richtung: 'vor', anzahl: 3 } });
    pruefe(clicks.filter(c => c === 'erzaehl-weiter').length === 3, 'blaettern vor 3x ausgefuehrt');
    pruefe(resVor === true, 'blaettern vor liefert true wenn geoeffnet');

    // D. 2 Seiten zurueck blaettern (Sheet geoeffnet)
    clicks.length = 0;
    const resZurueck = await appAktionAusfuehren({ aktion: 'blaettern', parameter: { richtung: 'zurueck', anzahl: 2 } });
    pruefe(clicks.filter(c => c === 'erzaehl-zurueck').length === 2, 'blaettern zurueck 2x ausgefuehrt');
    pruefe(resZurueck === true, 'blaettern zurueck liefert true wenn geoeffnet');

    // E. Oberstes Event oeffnen
    clicks.length = 0;
    const resEvt = await appAktionAusfuehren({ aktion: 'event_oeffnen', parameter: { index: 0 } });
    pruefe(clicks.includes('event-0'), 'event_oeffnen oeffnet Index 0');
    pruefe(resEvt === true, 'event_oeffnen liefert true');

    // F. Erstes Bild oeffnen
    clicks.length = 0;
    const resBild = await appAktionAusfuehren({ aktion: 'bild_oeffnen', parameter: { index: 0 } });
    pruefe(clicks.includes('bild-0'), 'bild_oeffnen oeffnet Index 0');
    pruefe(resBild === true, 'bild_oeffnen liefert true');

    // G. Notiz hinzufuegen (Sheet geoeffnet -> in erzaehl-text)
    clicks.length = 0;
    const resNotiz = await appAktionAusfuehren({ aktion: 'notiz_hinzufuegen', parameter: { text: 'Toller Sommertag' } });
    pruefe(elements['erzaehl-text'].value.includes('Toller Sommertag'), 'notiz_hinzufuegen traegt Text in erzaehl-text ein');
    pruefe(resNotiz === true, 'notiz_hinzufuegen liefert true im Erzaehlmodus');

    // H. Geschichte erzaehlen
    clicks.length = 0;
    const resGesch = await appAktionAusfuehren({ aktion: 'geschichte_erzaehlen' });
    pruefe(clicks.includes('ki-geschichte'), 'geschichte_erzaehlen klickt erzaehl-ki-geschichte-btn');
    pruefe(resGesch === true, 'geschichte_erzaehlen liefert true');

    // I. Neu vorsortieren
    clicks.length = 0;
    const resSort = await appAktionAusfuehren({ aktion: 'neu_vorsortieren' });
    pruefe(clicks.includes('neu-vorsortieren'), 'neu_vorsortieren klickt gruppen-neu-vorsortieren-btn');
    pruefe(resSort === true, 'neu_vorsortieren liefert true');

    // J. Speichern
    clicks.length = 0;
    const resSpeichern = await appAktionAusfuehren({ aktion: 'speichern' });
    pruefe(clicks.includes('speichern'), 'speichern klickt erzaehl-speichern-btn');
    pruefe(resSpeichern === true, 'speichern liefert true');

    // K. Schutz: Bei geschlossenem Sheet liefert blaettern false und klickt nicht
    elements['erzaehlen-sheet'].hidden = true;
    clicks.length = 0;
    const resBlaetternGeschlossen = await appAktionAusfuehren({ aktion: 'blaettern', parameter: { richtung: 'vor', anzahl: 1 } });
    pruefe(resBlaetternGeschlossen === false, 'blaettern liefert false wenn Sheet geschlossen');
    pruefe(clicks.filter(c => c === 'erzaehl-weiter').length === 0, 'blaettern klickt nicht auf erzaehl-weiter wenn Sheet geschlossen');

    // L. Notiz hinzufuegen bei geschlossenem Sheet -> schreibt in message-input
    elements['message-input'].value = '';
    const resNotizChat = await appAktionAusfuehren({ aktion: 'notiz_hinzufuegen', parameter: { text: 'Notiz fuer den Chat' } });
    pruefe(resNotizChat === true, 'notiz_hinzufuegen liefert true bei geschlossenem Erzählmodus');
    pruefe(elements['message-input'].value.includes('Notiz fuer den Chat'), 'notiz_hinzufuegen traegt Text in Chat-Input ein');

    // M. appSprachbefehlAusfuehren: liefert false, wenn keine Aktion ausgefuehrt werden konnte
    const fnBefehlMatch = appSrc.match(/async function appSprachbefehlAusfuehren\([\s\S]*?\n\}/);
    pruefe(!!fnBefehlMatch, 'appSprachbefehlAusfuehren extrahiert');
    global.API_BASE = 'http://localhost:8000';
    global.setMicStatus = () => {};
    const appSprachbefehlAusfuehren = new Function(`
        ${fnMatch[0]}
        ${fnBefehlMatch[0]}
        return appSprachbefehlAusfuehren;
    `)();

    // Mock fetch: gibt einen blaettern-Befehl zurueck
    global.fetch = async () => ({
        ok: true,
        json: async () => ({
            ist_befehl: true,
            aktionen: [{ aktion: 'blaettern', parameter: { richtung: 'vor', anzahl: 1 } }],
            antwort: 'Blättere 1 Bild vor',
        }),
    });

    // Sheet geschlossen -> Blättern scheitert -> appSprachbefehlAusfuehren liefert false
    elements['erzaehlen-sheet'].hidden = true;
    clicks.length = 0;
    const befehlErfolgGeschlossen = await appSprachbefehlAusfuehren('weiter');
    pruefe(befehlErfolgGeschlossen === false, 'appSprachbefehlAusfuehren liefert false wenn keine Aktion ausgefuehrt werden konnte');
    pruefe(clicks.filter(c => c === 'erzaehl-weiter').length === 0, 'keine Klicks wenn Aktion scheitert');

    // Sheet offen -> Blättern gelingt -> appSprachbefehlAusfuehren liefert true
    elements['erzaehlen-sheet'].hidden = false;
    clicks.length = 0;
    const befehlErfolgOffen = await appSprachbefehlAusfuehren('weiter');
    pruefe(befehlErfolgOffen === true, 'appSprachbefehlAusfuehren liefert true wenn Aktion erfolgreich');
    pruefe(clicks.filter(c => c === 'erzaehl-weiter').length === 1, 'Klick ausgefuehrt bei erfolgreichem Sprachbefehl');
}

console.log('\n3) LiveVoiceClient Test');
{
    // Extrahiere LiveVoiceClient
    const classMatch = appSrc.match(/class LiveVoiceClient[\s\S]*?\n\}/);
    pruefe(!!classMatch, 'class LiveVoiceClient extrahiert');

    const LiveVoiceClient = new Function(`
        ${classMatch[0]}
        return LiveVoiceClient;
    `)();

    const client = new LiveVoiceClient();
    pruefe(client.isConnected === false, 'Client initialisiert unverbunden');
    pruefe(typeof client.connect === 'function', 'connect() Methode vorhanden');
    pruefe(typeof client.sendAudioChunk === 'function', 'sendAudioChunk() Methode vorhanden');
    pruefe(typeof client.sendInterrupt === 'function', 'sendInterrupt() Methode vorhanden');
    pruefe(typeof client.disconnect === 'function', 'disconnect() Methode vorhanden');
}

console.log('\n4) RMS-Pegelberechnung (berechneRmsPegelFloat32)');
{
    const fnRmsMatch = appSrc.match(/function berechneRmsPegelFloat32[\s\S]*?\n\}/);
    pruefe(!!fnRmsMatch, 'berechneRmsPegelFloat32 Funktion gefunden');
    const berechneRms = new Function(`${fnRmsMatch[0]}; return berechneRmsPegelFloat32;`)();

    // Stille
    const stille = new Float32Array(320);
    pruefe(berechneRms(stille) === 0.0, 'Stille liefert exakt 0.0 RMS');

    // Vollausschlag 1.0
    const voll = new Float32Array(320).fill(1.0);
    pruefe(Math.abs(berechneRms(voll) - 1.0) < 1e-4, 'Vollausschlag liefert ~1.0 RMS');

    // Leer oder ungueltig
    pruefe(berechneRms([]) === 0.0, 'Leeres Array liefert 0.0');
    pruefe(berechneRms(null) === 0.0, 'null liefert 0.0');
}

console.log('\n5) LiveVoiceClient: 200-ms-Barge-In, 22-Frame-Nachlauf & UI-Diagnose');
{
    const fnRmsMatch = appSrc.match(/function berechneRmsPegelFloat32[\s\S]*?\n\}/);
    const fnPcmMatch = appSrc.match(/function pcmFloat32ZuInt16_16k[\s\S]*?\n\}/);
    const fnPegelMatch = appSrc.match(/function pegelAnzeigeSchritt[\s\S]*?\n\}/);
    const classMatch = appSrc.match(/class LiveVoiceClient[\s\S]*?\n\}/);

    const LiveVoiceClient = new Function(`
        ${fnRmsMatch[0]}
        ${fnPegelMatch[0]}
        ${fnPcmMatch[0]}
        ${classMatch[0]}
        return LiveVoiceClient;
    `)();

    // DOM-Elemente fuer Diagnose-UI
    const diagState = { textContent: '', style: {} };
    const diagBar = { style: {} };
    const diagText = { textContent: '' };
    const diagBox = { hidden: true, style: {} };
    const liveBtn = {
        attrs: {},
        classList: { toggle: (cls, on) => { liveBtn.attrs[cls] = on; } },
        setAttribute: (k, v) => { liveBtn.attrs[k] = v; }
    };

    global.document.getElementById = (id) => {
        if (id === 'live-voice-state') return diagState;
        if (id === 'live-voice-pegel-bar') return diagBar;
        if (id === 'live-voice-pegel-text') return diagText;
        if (id === 'live-voice-diagnose') return diagBox;
        if (id === 'live-voice-btn') return liveBtn;
        return null;
    };

    const client = new LiveVoiceClient();
    client.isCallActive = true;

    // A. Diagnose-UI Aktualisierung
    client.updateDiagnoseUi('listening', 0.42);
    pruefe(diagState.textContent === '🎙️ Hört dich …', 'updateDiagnoseUi zeigt den Zustand auf Deutsch (#795)');
    pruefe(diagBar.style.width === '42%', 'updateDiagnoseUi setzt Pegelbalken auf 42%');
    pruefe(diagText.textContent === '🎙️ 42 %', 'updateDiagnoseUi setzt Pegeltext auf 42 %');

    // B. 200-ms-Barge-In waehrend SPEAKING
    let interruptsSent = 0;
    let stopPlaybackCalled = false;
    let chunksSent = [];

    client.sendInterrupt = () => { interruptsSent++; };
    client.stopPlaybackImmediately = () => { stopPlaybackCalled = true; };
    client.sendAudioChunk = (buf) => { chunksSent.push(buf); };

    client.state = 'speaking';
    client.speakingSpeechFrames = 0;

    const lauterFrame = new Float32Array(320).fill(0.3); // Lautstaerke > vadThreshold (0.025)
    const pcmBuf = new ArrayBuffer(640);

    // 9 laute Frames reichen noch nicht (9 * 20 ms = 180 ms < 200 ms)
    for (let i = 0; i < 9; i++) {
        client.processPcmFrame20ms(lauterFrame, pcmBuf);
    }
    pruefe(interruptsSent === 0, '9 Frames (180 ms) loesen noch keinen Barge-In aus');
    pruefe(!stopPlaybackCalled, 'Wiedergabe laeuft nach 9 lauten Frames weiter');

    // 10. lauter Frame -> 200 ms erreicht -> Barge-In ausgeloest!
    client.processPcmFrame20ms(lauterFrame, pcmBuf);
    pruefe(interruptsSent === 1, '10 Frames (200 ms) loesen sendInterrupt aus');
    pruefe(stopPlaybackCalled === true, 'stopPlaybackImmediately wurde sofort gerufen');
    pruefe(client.state === 'interrupted', 'Client-State ist jetzt interrupted');

    // C. VAD-Gating mit 22-Frame-Nachlauf (450 ms)
    let speechEndSent = 0;
    client.sendSpeechEnd = () => { speechEndSent++; };
    chunksSent.length = 0;

    // Sprache beginnt im Ruhezustand
    client.state = 'idle';
    client.inUtterance = false;
    client.silenceFrames = 0;

    // 1 lauter Sprachframe -> utterance aktiv
    client.processPcmFrame20ms(lauterFrame, pcmBuf);
    pruefe(client.inUtterance === true, 'Lauter Frame aktiviert inUtterance');
    pruefe(client.state === 'listening', 'State wechselt nach listening');

    // Stille setzt ein: 22 Stilleframes (440 ms) duerfen noch KEIN speech_end feuern (#781)
    const stillerFrame = new Float32Array(320).fill(0.0);
    for (let i = 0; i < 22; i++) {
        client.processPcmFrame20ms(stillerFrame, pcmBuf);
    }
    pruefe(speechEndSent === 0, '22 Stilleframes (440 ms) brechen Denkpause nicht mehr ab (#781)');
    pruefe(client.silenceFrames === 22, 'silenceFrames zaehlt bis 22');

    // Bis 74 Stilleframes (1480 ms) noch kein speech_end
    for (let i = 22; i < 74; i++) {
        client.processPcmFrame20ms(stillerFrame, pcmBuf);
    }
    pruefe(speechEndSent === 0, '74 Stilleframes (1480 ms) senden noch kein speech_end');

    // 75. Stilleframe -> Nachlauf voll (1500 ms) -> speech_end ausgeloest!
    client.processPcmFrame20ms(stillerFrame, pcmBuf);
    pruefe(speechEndSent === 1, '75. Stilleframe (1500 ms) loest sendSpeechEnd aus (#781)');
    pruefe(client.inUtterance === false, 'inUtterance wird nach speech_end zurueckgesetzt');
    pruefe(client.state === 'thinking', 'State wechselt nach thinking');

    // D. Beim Nachdenken entscheidet der Server nach dem Wortlaut (#795) + Mute-Schalter
    let bargeInThinking = 0;
    client.sendInterrupt = () => { bargeInThinking++; };
    client.state = 'thinking';
    client.speakingSpeechFrames = 0;
    chunksSent.length = 0;
    for (let i = 0; i < 10; i++) {
        client.processPcmFrame20ms(lauterFrame, pcmBuf);
    }
    pruefe(bargeInThinking === 0 && client.state === 'thinking', 'Lautstaerke allein bricht das Nachdenken nicht ab');
    pruefe(chunksSent.length === 10, 'das Gesprochene geht trotzdem an den Server');
    pruefe(client.toggleMute() === true, 'toggleMute schaltet stumm');
    pruefe(client.toggleMute() === false, 'erneutes toggleMute hebt stumm auf');
}

console.log('\n6) Auto-Anruf-UI, Blob-CSP & PC-Jobs-Anbindung');
{
    const htmlPath = path.resolve(__dirname, '../index.html');
    const htmlSrc = fs.readFileSync(htmlPath, 'utf8');

    pruefe(appSrc.includes('_base64ZuBlobUrl('), '_base64ZuBlobUrl in app.js vorhanden');
    pruefe(!appSrc.includes("'data:audio/mp3;base64,'"), 'kein CSP-blockiertes data:audio/mp3 in app.js');
    const cssVer = /style\.css\?v=(\d{8}[A-Z])/.exec(htmlSrc);
    pruefe(Boolean(cssVer && cssVer[1] >= '20261121C'), 'style.css Cache-Version >= 20261121C');
    const appVer = /app\.js\?v=(\d{8}[A-Z])/.exec(htmlSrc);
    pruefe(Boolean(appVer && appVer[1] >= '20261121C'), 'app.js Cache-Version >= 20261121C');

    for (const id of [
        'car-call-btn', 'car-call-overlay', 'car-call-state', 'car-call-pegel-bar',
        'car-call-du', 'car-call-agent', 'car-call-tool',
        'car-call-bargein', 'car-call-mute', 'car-call-hangup',
    ]) {
        const re = new RegExp(`id="${id}"`, 'g');
        const treffer = htmlSrc.match(re) || [];
        pruefe(treffer.length === 1, `genau eine HTML-Kennung: ${id}`);
    }
    pruefe(!htmlSrc.includes('id="car-call-pc-jobs"'), 'ueberfluessiger PC-Jobs-Knopf im Telefonmodus entfernt (#781)');
    pruefe(/this\.maxSilenceFrames\s*=\s*75\b/.test(appSrc), 'Stille-Grenze im Frontend bei 75 Frames / 1500 ms (#781)');
    pruefe(Boolean(appVer && appVer[1] >= '20261229A'), 'app.js Cache-Version >= 20261229A (#781)');
}

console.log('\n7) Ein Knopf „Orbi“ mit Auto-Schalter (S2a, 24.11.2026)');
{
    const htmlSrc = fs.readFileSync(path.resolve(__dirname, '../index.html'), 'utf8');
    const cssSrc = fs.readFileSync(path.resolve(__dirname, '../style.css'), 'utf8');

    // Name: Der Sprachassistent heißt Orbi, nirgends mehr Jarvis
    pruefe(!/jarvis/i.test(appSrc), 'kein „Jarvis“ mehr in app.js');
    pruefe(!/jarvis/i.test(htmlSrc), 'kein „Jarvis“ mehr in index.html');
    pruefe(!/jarvis/i.test(cssSrc), 'kein „Jarvis“ mehr in style.css');

    // Ein Knopf: Orbi + Auto-Schalter in einer Gruppe
    const iGruppe = htmlSrc.indexOf('class="orbi-knopf"');
    const iLive = htmlSrc.indexOf('id="live-voice-btn"');
    const iAuto = htmlSrc.indexOf('id="car-call-btn"');
    const iEnde = htmlSrc.indexOf('<!-- /orbi-knopf -->');
    pruefe(iGruppe > -1 && iGruppe < iLive && iLive < iAuto && iAuto < iEnde, 'Orbi-Knopf und Auto-Schalter in einer Gruppe');
    const liveBlock = htmlSrc.slice(iLive, htmlSrc.indexOf('</button>', iLive));
    pruefe(liveBlock.includes('Orbi'), 'Hauptknopf heißt „Orbi“');
    const autoBlock = htmlSrc.slice(iAuto, htmlSrc.indexOf('</button>', iAuto));
    pruefe(/Schalter/.test(autoBlock), 'Auto-Knopf ist als Schalter beschriftet');
    pruefe(cssSrc.includes('.orbi-knopf'), 'Stil für .orbi-knopf vorhanden');

    // Orbi startet mit der gespeicherten Auto-Einstellung statt sie zurückzusetzen
    pruefe(!appSrc.includes('this.carMode = !!(opts && opts.carMode)'), 'startCall setzt den Auto-Schalter nicht mehr zurück');
    pruefe(/document\.getElementById\('car-call-btn'\)\?\.addEventListener\('click', \(\) => \{\r?\n\s*window\.liveVoiceClient\?\.toggleAutoModus\(\);/.test(appSrc),
        'Auto-Knopf ruft toggleAutoModus auf (zeilenenden-tolerant)');

    // Verhalten des Schalters
    const fnRmsMatch = appSrc.match(/function berechneRmsPegelFloat32[\s\S]*?\n\}/);
    const fnPcmMatch = appSrc.match(/function pcmFloat32ZuInt16_16k[\s\S]*?\n\}/);
    const fnPegelMatch = appSrc.match(/function pegelAnzeigeSchritt[\s\S]*?\n\}/);
    const classMatch = appSrc.match(/class LiveVoiceClient[\s\S]*?\n\}/);
    const LiveVoiceClient = new Function(`
        ${fnRmsMatch[0]}
        ${fnPegelMatch[0]}
        ${fnPcmMatch[0]}
        ${classMatch[0]}
        return LiveVoiceClient;
    `)();
    const speicher = {};
    global.localStorage = { getItem: (k) => (k in speicher ? speicher[k] : null), setItem: (k, v) => { speicher[k] = String(v); } };
    const autoBtn = { attrs: {}, classList: { toggle: (c, an) => { autoBtn.attrs['class:' + c] = an; } }, setAttribute: (k, v) => { autoBtn.attrs[k] = v; } };
    const overlay = { hidden: true };
    global.document.getElementById = (id) => (id === 'car-call-btn' ? autoBtn : (id === 'car-call-overlay' ? overlay : null));

    const client = new LiveVoiceClient();
    pruefe(client.carMode === false, 'ohne gespeicherte Einstellung: Auto aus');
    pruefe(client.toggleAutoModus() === true, 'toggleAutoModus schaltet Auto ein');
    pruefe(client.isCallActive === false, 'Schalter startet kein Gespräch');
    pruefe(autoBtn.attrs['aria-pressed'] === 'true', 'Schalter zeigt „gedrückt“');
    pruefe(speicher.orbi_auto === '1', 'Einstellung wird gespeichert');
    pruefe(new LiveVoiceClient().carMode === true, 'neuer Client übernimmt die gespeicherte Einstellung');

    const gesendet = [];
    client.isCallActive = true;
    client.isConnected = true;
    client.ws = { readyState: 1, send: (t) => gesendet.push(JSON.parse(t)) };
    pruefe(client.toggleAutoModus() === false, 'im Gespräch: Auto wieder aus');
    pruefe(gesendet.length === 1 && gesendet[0].type === 'config' && gesendet[0].car_mode === false,
        'im Gespräch wird car_mode live ans Backend gemeldet (auch zurück auf aus)');
    pruefe(overlay.hidden === true, 'ohne Auto kein Auto-Overlay');
    pruefe(speicher.orbi_auto === '0', 'Aus-Zustand wird gespeichert');

    // Deep Link ?anruf=auto (Hermes-Anmerkung 24.11.): Schalter zeigt sofort „Auto an“, Overlay sichtbar,
    // die gespeicherte Einstellung bleibt unberührt (einmaliger Einstieg, keine Dauer-Umstellung).
    const dl = new LiveVoiceClient();
    autoBtn.attrs = {};
    overlay.hidden = true;
    pruefe(typeof dl.deepLinkAutoAnwenden === 'function', 'deepLinkAutoAnwenden vorhanden');
    pruefe(dl.deepLinkAutoAnwenden && dl.deepLinkAutoAnwenden('?anruf=auto') === true, 'Deep Link ?anruf=auto erkannt');
    pruefe(dl.carMode === true, 'Deep Link schaltet Auto ein');
    pruefe(autoBtn.attrs['aria-pressed'] === 'true', 'Schalter zeigt nach dem Deep Link sofort „gedrückt“');
    pruefe(overlay.hidden === false, 'Auto-Overlay ist nach dem Deep Link sichtbar');
    pruefe(speicher.orbi_auto === '0', 'Deep Link ändert die gespeicherte Einstellung nicht');
    const ohne = new LiveVoiceClient();
    pruefe(ohne.deepLinkAutoAnwenden && ohne.deepLinkAutoAnwenden('?x=1') === false && ohne.carMode === false,
        'ohne ?anruf=auto passiert nichts');
    pruefe(appSrc.includes('window.liveVoiceClient.deepLinkAutoAnwenden(location.search)'),
        'DOMContentLoaded nutzt deepLinkAutoAnwenden');
    delete global.localStorage;
}

console.log('\n8) Live-Voice Zuverlässigkeit: Mobile-AudioContext, Echo-Schutz, Fehler-Feedback (09.12.2026)');
{
    const htmlPath = path.resolve(__dirname, '../index.html');
    const htmlSrc = fs.readFileSync(htmlPath, 'utf8');
    const appVer = /app\.js\?v=(\d{8}[A-Z])/.exec(htmlSrc);
    pruefe(!!appVer && appVer[1] >= '20261209A', 'app.js Cache-Version >= 20261209A');
    for (const id of ['live-voice-hinweis', 'live-voice-bargein', 'live-voice-hangup']) {
        const treffer = (htmlSrc.match(new RegExp(`id="${id}"`, 'g')) || []).length;
        pruefe(treffer === 1, `genau eine HTML-Kennung: ${id}`);
    }

    const fnRmsMatch = appSrc.match(/function berechneRmsPegelFloat32[\s\S]*?\n\}/);
    const fnPcmMatch = appSrc.match(/function pcmFloat32ZuInt16_16k[\s\S]*?\n\}/);
    const fnPegelMatch = appSrc.match(/function pegelAnzeigeSchritt[\s\S]*?\n\}/);
    const classMatch = appSrc.match(/class LiveVoiceClient[\s\S]*?\n\}/);
    const LiveVoiceClient = new Function(`
        ${fnRmsMatch[0]}
        ${fnPegelMatch[0]}
        ${fnPcmMatch[0]}
        ${classMatch[0]}
        return LiveVoiceClient;
    `)();

    const hinweisEl = { textContent: '' };
    const micEl = { textContent: '', hidden: true };
    global.document.getElementById = (id) => {
        if (id === 'live-voice-hinweis') return hinweisEl;
        if (id === 'mic-status') return micEl;
        return null;
    };

    const client = new LiveVoiceClient();
    client.isCallActive = true;

    // Echo-Schutz waehrend SPEAKING: leises Lautsprecher-Echo (0.04) darf Orbi nicht unterbrechen
    let interrupts = 0;
    client.sendInterrupt = () => { interrupts++; };
    client.state = 'speaking';
    const echoFrame = new Float32Array(320).fill(0.04);
    const pcmBuf = new ArrayBuffer(640);
    for (let i = 0; i < 15; i++) client.processPcmFrame20ms(echoFrame, pcmBuf);
    pruefe(interrupts === 0, 'Echo-Schutz: leises Echo (0.04) unterbricht Orbi beim Sprechen nicht');

    // AudioContext-Wiedergabe (Autoplay-sicher) + sofortiges stop() bei stopPlaybackImmediately
    let started = false;
    let stopped = false;
    client.audioContext = {
        state: 'running',
        destination: {},
        decodeAudioData: async () => ({ duration: 1.0 }),
        createBufferSource: () => ({
            buffer: null,
            onended: null,
            connect: () => {},
            start: () => { started = true; },
            stop: () => { stopped = true; },
            disconnect: () => {},
        }),
    };
    client.state = 'idle';
    client.enqueueTtsAudio(Buffer.from('ID3test').toString('base64'), 'Hallo.');
    await new Promise((r) => setTimeout(r, 15));
    pruefe(started === true, 'AudioContext-Wiedergabe startet BufferSource direkt');
    client.stopPlaybackImmediately();
    pruefe(stopped === true, 'stopPlaybackImmediately stoppt laufenden AudioContext-BufferSource');

    // Sichtbare Fehlermeldung statt stillem Verschlucken
    client._fehlerZeigen('Mikrofon-Zugriff verweigert.');
    pruefe(micEl.hidden === false && micEl.textContent.includes('Mikrofon-Zugriff verweigert'), 'Fehler wird sichtbar in #mic-status angezeigt');
    pruefe(hinweisEl.textContent.includes('Mikrofon-Zugriff verweigert'), 'Fehler wird sichtbar in #live-voice-hinweis angezeigt');
}

console.log('\n5b) Ruheanzeige: Pegel geglaettet und gedrosselt (Issue #343)');
{
    const fnPegelMatch = appSrc.match(/function pegelAnzeigeSchritt[\s\S]*?\n\}/);
    pruefe(!!fnPegelMatch, 'pegelAnzeigeSchritt Funktion gefunden');
    const schritt = new Function(`${fnPegelMatch[0]}; return pegelAnzeigeSchritt;`)();

    // Anstieg: sofort anzeigen
    const anstieg = schritt(0.2, 0.5, 10);
    pruefe(anstieg.wert === 0.5 && anstieg.anzeigen === true, 'Anstieg springt sofort auf den neuen Wert');

    // Sanfter Abfall: Peak-Hold haelt den Wert, Anzeige gedrosselt
    const abfall = schritt(0.8, 0.1, 20);
    pruefe(Math.abs(abfall.wert - 0.752) < 1e-9 && abfall.anzeigen === false, 'Abfall: Peak-Hold (0.94) haelt den Wert, Anzeige gedrosselt');

    // Abfall nach 150 ms: Update erlaubt
    const abfallSpaet = schritt(0.8, 0.1, 150);
    pruefe(abfallSpaet.anzeigen === true, 'Abfall wird nach 150 ms aktualisiert');

    // Gleichstand: kein Dauer-Update
    const gleich = schritt(0.5, 0.5, 10);
    pruefe(gleich.wert === 0.5 && gleich.anzeigen === false, 'Gleichstand loest kein Update aus');

    // Robustheit: ungueltige Eingaben
    const kaputt = schritt(NaN, undefined, NaN);
    pruefe(kaputt.wert === 0 && kaputt.anzeigen === false, 'Ungueltige Werte ergeben 0 ohne Update');

    // Der Frame-Loop nutzt die Ruheanzeige statt direktem updateDiagnoseUi (zeilenenden-tolerant)
    const appSrcN = appSrc.replace(/\r\n/g, '\n');
    pruefe(appSrcN.includes('pegelAnzeigeSchritt(this._pegelAnzeige, rms, jetztMs - this._pegelLetzteAnzeigeMs)'), 'processPcmFrame20ms nutzt die gedrosselte Anzeige');
    pruefe(!/this\.rmsLevel = rms;\s*\n\s*this\.updateDiagnoseUi\(this\.state, rms\)/.test(appSrcN), 'kein ungedrosseltes updateDiagnoseUi pro Frame mehr');
}

console.log('\n6) Echo-Schutz: wiedergabe_ende wird genau einmal gemeldet (Issue: Orbi im Auto)');
{
    const fnRmsMatch = appSrc.match(/function berechneRmsPegelFloat32[\s\S]*?\n\}/);
    const fnPegelMatch = appSrc.match(/function pegelAnzeigeSchritt[\s\S]*?\n\}/);
    const fnPcmMatch = appSrc.match(/function pcmFloat32ZuInt16_16k[\s\S]*?\n\}/);
    const classMatch = appSrc.match(/class LiveVoiceClient[\s\S]*?\n\}/);
    const LiveVoiceClient = new Function(`
        ${fnRmsMatch[0]}
        ${fnPegelMatch[0]}
        ${fnPcmMatch[0]}
        ${classMatch[0]}
        return LiveVoiceClient;
    `)();
    const client = new LiveVoiceClient();
    const gesendet = [];
    client.ws = { readyState: 1, send: (m) => gesendet.push(m) };
    client.isCallActive = true;
    client.state = 'idle';
    client._wiedergabeGemeldet = false;
    client._playNextInQueue();
    pruefe(gesendet.length === 1 && JSON.parse(gesendet[0]).type === 'wiedergabe_ende', 'Queue-Ende meldet wiedergabe_ende genau einmal');
    client._playNextInQueue();
    pruefe(gesendet.length === 1, 'kein zweites Mal gemeldet');
    client._wiedergabeGemeldet = false;
    client.stopPlaybackImmediately();
    client._playNextInQueue();
    pruefe(gesendet.length === 1, 'nach stopPlaybackImmediately (Barge) keine Meldung');
}

console.log('\n7) Orbi hoert sich nicht selbst (Issue #689)');
{
    const teile = [/function berechneRmsPegelFloat32[\s\S]*?\n\}/, /function pegelAnzeigeSchritt[\s\S]*?\n\}/,
        /function pcmFloat32ZuInt16_16k[\s\S]*?\n\}/, /class LiveVoiceClient[\s\S]*?\n\}/].map((r) => appSrc.match(r)[0]);
    const Klasse = new Function(teile.join('\n') + '\nreturn LiveVoiceClient;')();
    const neu = () => {
        const c = new Klasse();
        c.gesendet = [];
        c.ws = { readyState: 1, send: (m) => c.gesendet.push(typeof m === 'string' ? JSON.parse(m).type : 'ton') };
        c.isConnected = true;
        c.isCallActive = true;
        c.audioQueue.push({ audioB64: '', sentence: 'Satz' });
        c._playNextInQueue();                       // Orbi spricht
        c._playbackStartedAt = Date.now() - 5000;   // Schutzzeit am Satzanfang ist vorbei
        return c;
    };
    const bild = (pegel) => new Float32Array(320).fill(pegel);
    const ton = new ArrayBuffer(640);
    const hoere = (c, pegel, anzahl) => { for (let i = 0; i < anzahl; i++) c.processPcmFrame20ms(bild(pegel), ton); };

    let c = neu();
    hoere(c, 0.05, 40);                             // eigene Stimme aus dem Lautsprecher
    hoere(c, 0.001, 30);                            // Satzpause
    pruefe(c.gesendet.length === 0, 'eigene Stimme geht waehrend der Wiedergabe nicht an den Server');
    pruefe(c.state === 'speaking', 'Satzpause beendet das Sprechen nicht');
    hoere(c, 0.05, 40);
    pruefe(c.state === 'speaking' && c.gesendet.length === 0, 'danach unterbricht Orbi sich nicht selbst');

    c = neu();
    hoere(c, 0.09, 6); hoere(c, 0.001, 1);
    for (let i = 0; i < 60; i++) { hoere(c, 0.09, 6); hoere(c, 0.001, 1); }
    hoere(c, 0.09, 12);
    pruefe(c.state === 'speaking', 'lautes Echo hebt die Schwelle zum Unterbrechen');
    hoere(c, 0.4, 12);
    pruefe(c.state !== 'speaking' && c.gesendet[0] === 'interrupt' && c.gesendet[1] === 'ton',
        'der Nutzer kann weiter per Stimme unterbrechen, sein Satzanfang geht mit');

    c = neu();
    c.currentAudio = null;                          // Ton wird gerade entpackt
    let gestartet = 0;
    c._playNextInQueue = () => { gestartet++; };
    c.enqueueTtsAudio('', 'zweiter Satz');
    pruefe(gestartet === 0 && c.audioQueue.length === 1, 'zweiter Satz wartet, bis der erste fertig ist');
}

    if (fehler > 0) {
        console.error(`\nFEHLER: ${fehler}`);
        process.exit(1);
    } else {
        console.log('\nalle Prüfungen grün');
        process.exit(0);
    }
}

main().catch(err => {
    console.error('Unerwarteter Fehler im Test:', err);
    process.exit(1);
});
