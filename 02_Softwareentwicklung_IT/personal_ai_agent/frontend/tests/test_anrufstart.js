const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(__dirname + '/../app.js', 'utf8');
const klasse = src.match(/class LiveVoiceClient[\s\S]*?\n\}/)[0];

function probe(getUserMedia, fetch) {
    const Client = vm.runInNewContext('(' + klasse + ')', {
        window: {}, navigator: {mediaDevices: {getUserMedia}}, fetch
    });
    const c = Object.create(Client.prototype);
    for (const name of ['_aktuellerChat','_androidAnrufAudio','updateDiagnoseUi','_wakeLockStarten',
        '_mediaSessionEinrichten','_statusAnzeigeSofort','_wakeLockFreigeben','stopPlaybackImmediately',
        'disconnect','connect','_fehlerZeigen']) c[name] = () => {};
    return c;
}

test('Auflegen während Sitzungsstart fordert kein Mikrofon mehr an', async () => {
    let aufrufe = 0;
    const c = probe(() => aufrufe++, async () => ({ok:true, json:async () => ({})}));
    c.connect = () => aufrufe++;
    const start = c.startCall();
    c.stopCall();
    await start;
    assert.equal(aufrufe, 0);
});

for (const fehler of [false, true]) {
    test('Neuer Anruf bleibt bei verspäteter ' + (fehler ? 'Ablehnung' : 'Freigabe') + ' aktiv', async () => {
        const anfragen = [];
        const c = probe(() => new Promise((ok, nein) => anfragen.push({ok, nein})));
        const alt = c.startCall();
        c.stopCall();
        const neu = c.startCall();
        let gestoppt = 0;
        if (fehler) anfragen[0].nein(new Error('Test'));
        else anfragen[0].ok({getTracks: () => [{stop: () => gestoppt++}]});
        await alt;
        assert.equal(gestoppt, fehler ? 0 : 1);
        assert.equal(c.isCallActive, true);
        assert.ok(!c.audioStream);
        c.stopCall();
        anfragen[1].nein(new Error('Testende'));
        await neu;
    });
}

test('Auflegen während Audiomodul lädt beendet die Spur und verhindert Anschluss', async () => {
    let bereit, gestoppt = 0, angeschlossen = 0;
    const c = probe(async () => ({getTracks: () => [{stop: () => gestoppt++}]}));
    c.audioContext = {
        close() {},
        audioWorklet: {addModule: () => new Promise(ok => { bereit = ok; })},
        createMediaStreamSource: () => angeschlossen++
    };
    const start = c.startCall();
    await new Promise(ok => setImmediate(ok));
    c.stopCall();
    bereit();
    await start;
    assert.equal(gestoppt, 1);
    assert.equal(angeschlossen, 0);
    assert.equal(c.isCallActive, false);
});
