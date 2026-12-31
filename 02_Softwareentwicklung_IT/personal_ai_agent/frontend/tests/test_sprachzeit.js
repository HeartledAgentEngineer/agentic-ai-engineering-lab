// test_sprachzeit.js — Lokale Messung vom gesendeten Sprachende bis zum ersten Wiedergabestart (#954).
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const src = fs.readFileSync(path.join(__dirname, '..', 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const klasse = src.match(/class LiveVoiceClient[\s\S]*?\n\}/)[0];
const warten = () => new Promise(ok => setImmediate(ok));

function probe({ wsOpen = true, wsThrows = false, htmlAudio = false, playRejects = false } = {}) {
    let uhrMs = 1000;
    const gesendet = [];
    const latenzEl = { textContent: '', hidden: true };
    const speicherAufrufe = [];
    const fakeStorage = {
        setItem(...a) { speicherAufrufe.push(a); },
        getItem() { return null; },
    };
    const fakeDoc = {
        getElementById(id) { return id === 'live-voice-latenz' ? latenzEl : null; },
    };
    class FakeAudio {
        play() {
            return playRejects ? Promise.reject(new Error('blockiert')) : Promise.resolve();
        }
        pause() {}
    }
    const Client = vm.runInNewContext('(' + klasse + ')', {
        Audio: FakeAudio,
        window: { Audio: FakeAudio },
        document: fakeDoc,
        localStorage: fakeStorage,
        sessionStorage: fakeStorage,
        WebSocket: { OPEN: 1 },
        speakResponse: () => {},
    });
    const c = Object.assign(Object.create(Client.prototype), {
        isCallActive: true,
        isConnected: wsOpen,
        ws: {
            readyState: wsOpen ? 1 : 3,
            send(daten) {
                if (wsThrows) throw new Error('send fehlgeschlagen');
                gesendet.push(daten);
            },
        },
        audioQueue: [],
        _wiedergabeGemeldet: true,
        _antwortStartMs: null,
        _letzteAntwortMs: null,
        _jetztMs: () => uhrMs,
        _base64ZuArrayBuffer: () => new ArrayBuffer(1),
        _base64ZuBlobUrl: () => 'blob:test',
        _audioUrlFreigeben() {},
        updateDiagnoseUi() {},
        _fehlerZeigen() {},
        audioContext: htmlAudio ? null : {
            decodeAudioData: () => Promise.resolve({}),
            createBufferSource: () => ({ connect() {}, start() {} }),
        },
    });
    return {
        c,
        latenzEl,
        gesendet,
        speicherAufrufe,
        vor(ms) { uhrMs += ms; },
    };
}

test('Begruessung vor erstem speech_end wird nicht gemessen', async () => {
    const { c, latenzEl, vor } = probe();
    vor(500);
    c.enqueueTtsAudio('AA==', 'Hallo Sebastian!');
    await warten();
    assert.equal(c._letzteAntwortMs, null);
    assert.equal(latenzEl.hidden, true);
    assert.equal(latenzEl.textContent, '');
});

test('Gesendetes Sprachende bis erster Wiedergabestart (inkl. Zwischenansage) wird gemessen; spaetere Saetze nicht', async () => {
    const { c, latenzEl, gesendet, speicherAufrufe, vor } = probe();
    assert.equal(c.sendSpeechEnd(), true);
    vor(840);
    // Erster Ton (z. B. Zwischenansage „Ich schaue nach“) zaehlt
    c.enqueueTtsAudio('AA==', 'Ich schaue nach.');
    await warten();
    assert.equal(c._letzteAntwortMs, 840);
    assert.equal(latenzEl.hidden, false);
    assert.equal(latenzEl.textContent, '⏱ 840 ms');

    // Spaeterer Satz derselben Antwort darf die Messung nicht ueberschreiben
    vor(1600);
    c._currentSourceNode = null;
    c._wiedergabeGemeldet = true;
    c.enqueueTtsAudio('AA==', 'Hier ist das Ergebnis.');
    await warten();
    assert.equal(c._letzteAntwortMs, 840);
    assert.equal(latenzEl.textContent, '⏱ 840 ms');

    // Naechste Frage -> neuer Messwert in Sekunden
    vor(200);
    assert.equal(c.sendSpeechEnd(), true);
    vor(1450);
    c._currentSourceNode = null;
    c._wiedergabeGemeldet = true;
    c.enqueueTtsAudio('AA==', 'Zweite Antwort.');
    await warten();
    assert.equal(c._letzteAntwortMs, 1450);
    assert.equal(latenzEl.textContent, '⏱ 1,5 s');

    // Keine Uebertragung oder Speicherung der Messwerte
    assert.deepEqual(gesendet, [
        JSON.stringify({ type: 'speech_end' }),
        JSON.stringify({ type: 'speech_end' }),
    ]);
    assert.deepEqual(speicherAufrufe, []);
});

test('Nicht gesendetes oder fehlgeschlagenes speech_end startet keine Messung', async () => {
    const zu = probe({ wsOpen: false });
    assert.equal(zu.c.sendSpeechEnd(), false);
    zu.vor(700);
    zu.c.enqueueTtsAudio('AA==', 'Antwort');
    await warten();
    assert.equal(zu.c._letzteAntwortMs, null);

    const fehler = probe({ wsThrows: true });
    assert.equal(fehler.c.sendSpeechEnd(), false);
    fehler.vor(700);
    fehler.c.enqueueTtsAudio('AA==', 'Antwort');
    await warten();
    assert.equal(fehler.c._letzteAntwortMs, null);
});

test('HTMLAudio-Fallback misst erst bei aufgeloestem play() und nicht bei Blockierung', async () => {
    const ok = probe({ htmlAudio: true, playRejects: false });
    ok.c.sendSpeechEnd();
    ok.vor(1200);
    ok.c.enqueueTtsAudio('AA==', 'Fallback-Ton');
    await warten();
    assert.equal(ok.c._letzteAntwortMs, 1200);
    assert.equal(ok.latenzEl.textContent, '⏱ 1,2 s');

    const block = probe({ htmlAudio: true, playRejects: true });
    block.c.sendSpeechEnd();
    block.vor(1200);
    block.c.enqueueTtsAudio('AA==', 'Blockiert');
    await warten();
    assert.equal(block.c._letzteAntwortMs, null);
    assert.equal(block.latenzEl.hidden, true);
});

test('index.html enthaelt #live-voice-latenz und aktuellen Cache-Stand', () => {
    assert.ok(html.includes('id="live-voice-latenz"'));
    const m = html.match(/app\.js\?v=(\d{8}[A-Z])/);
    assert.ok(m && m[1] >= '20261231E');
});
