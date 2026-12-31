const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(__dirname + '/../app.js', 'utf8');
const klasse = src.match(/class LiveVoiceClient[\s\S]*?\n\}/)[0];

function probe() {
    const timer = [], sockets = [];
    class WebSocket {
        constructor(url) { this.url = url; sockets.push(this); }
        close() {}
        send() {}
    }
    const Client = vm.runInNewContext('(' + klasse + ')', {
        WebSocket, setTimeout(fn) { timer.push(fn); return timer.length; }, clearTimeout() {}, window: {}
    });
    const c = Object.create(Client.prototype);
    for (const name of ['_androidAnrufAudio','updateDiagnoseUi','_wakeLockFreigeben','_mediaSessionEinrichten',
        '_statusAnzeigeSofort','stopPlaybackImmediately','_autoUiAktualisieren','webSchalterSenden']) c[name] = () => {};
    Object.assign(c, {isCallActive:true, _reconnectAttempts:0, _maxReconnectAttempts:3,
        _fehlerZeigen(text) { this.fehler = text; }});
    c.connect('eins', 'chat1');
    return {c,timer,sockets};
}

test('Verspätete Signale ändern das neue Gespräch nicht', () => {
    const {c,timer,sockets} = probe();
    c.disconnect();
    c.connect('zwei', 'chat2');
    sockets[1].onopen();
    c._anfrageLaeuft = true;
    sockets[0].onclose();
    sockets[0].onerror();
    assert.ok(c.isConnected && c._anfrageLaeuft && !c.fehler);
    assert.equal(timer.length, 0);
});

test('Alter Timer ersetzt keine neue Verbindung', () => {
    const {c,timer,sockets} = probe();
    sockets[0].onclose();
    c.connect('zwei', 'chat2');
    timer.shift()();
    assert.equal(sockets.length, 2);
});

test('Drei Wiederholungen im selben Chat, dann Mikrofon frei', () => {
    const {c,timer,sockets} = probe();
    let beendet = 0;
    c.audioStream = {getTracks: () => [{stop: () => beendet++}]};
    for (let i=0; i<3; i++) {
        sockets[i].onclose();
        timer.shift()();
        assert.equal(sockets[i+1].url, sockets[0].url);
        assert.equal(beendet, 0);
    }
    sockets[3].onclose();
    assert.equal(beendet, 1);
    assert.equal(c.isCallActive, false);
    assert.match(c.fehler, /unterbrochen/);
});
