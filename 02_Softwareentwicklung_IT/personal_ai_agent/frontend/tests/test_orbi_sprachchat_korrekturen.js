const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

// Bestehende Testhilfen wiederverwenden, ihre vier Tests hier nicht erneut anmelden.
const support = { __dirname, console, Buffer, URLSearchParams, setTimeout, clearTimeout, setInterval, clearInterval,
    require: id => id === 'node:test' ? { test() {} } : require(id) };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'test_orbi_sprachchat.js'), 'utf8') +
    '\nthis.hilfen = { baueSandbox, ladeLiveVoiceClient };', support);
const h = support.hilfen;
function sprachClient(extra = {}) {
    const sandbox = h.baueSandbox(extra);
    h.ladeLiveVoiceClient(sandbox);
    return { sandbox, client: new sandbox.LiveVoiceClient() };
}
function uhrClient() {
    let zeit = 0, id = 0;
    const timers = new Map();
    const element = () => ({ textContent: '', hidden: false, style: {}, dataset: {},
        setAttribute() {}, classList: { toggle() {}, add() {}, remove() {} } });
    const elements = { 'live-voice-state': element(), 'car-call-state': element() };
    class UhrDatum extends Date { static now() { return zeit; } }
    const setzen = (fn, delay) => { timers.set(++id, { fn, at: zeit + Number(delay || 0) }); return id; };
    const s = sprachClient({ Date: UhrDatum, performance: { now: () => zeit }, setTimeout: setzen,
        clearTimeout: id => timers.delete(id), document: { getElementById: id => elements[id] || null } });
    s.client.carMode = true; s.client.isCallActive = true;
    function weiter(ms) {
        const ende = zeit + ms;
        let n = 0;
        while (true) {
            const next = [...timers.entries()].filter(([, t]) => t.at <= ende).sort((a,b) => a[1].at-b[1].at)[0];
            if (!next) break;
            assert.ok(++n < 1000, 'Keine endlose Statusplanung');
            zeit = next[1].at; timers.delete(next[0]); next[1].fn();
        }
        zeit = ende;
    }
    return { ...s, elements, weiter };
}

test('Telefonanzeige haelt den Zustand genauso wie die Liveanzeige', () => {
    const s = uhrClient();
    s.client.updateDiagnoseUi('listening', 0);
    const vorher = s.elements['car-call-state'].textContent;
    s.client.updateDiagnoseUi('thinking', 0);
    assert.equal(s.client.state, 'thinking');
    assert.equal(s.elements['car-call-state'].textContent, vorher, 'Telefonanzeige darf die Haltefrist nicht umgehen');
    const ref = uhrClient(); ref.client.updateDiagnoseUi('thinking', 0);
    const ziel = ref.elements['car-call-state'].textContent;
    for (let i=0; i<6; i++) { s.weiter(100); s.client.updateDiagnoseUi(null, 0.1); }
    assert.equal(s.elements['car-call-state'].textContent, ziel, 'Pegelmeldungen duerfen die Anzeige nicht endlos verschieben');
});

test('REST und WebSocket behalten den Chat vom Gespraechsstart', async () => {
    const starts = [], sockets = [];
    let s;
    s = sprachClient({ state: { conversationId: 'conv_code' },
        fetch: async (url, opts) => {
            if (url.endsWith('/session/start')) {
                starts.push(JSON.parse(opts.body));
                s.sandbox.state.conversationId = 'conv_main';
            }
            return { ok: true, json: async () => ({ session_id: 'synthetisch-start' }) };
        },
        WebSocket: class { constructor(url) { this.url=url; this.readyState=1; sockets.push(this); } send() {} close() {} }
    });
    try {
        await s.client.startCall();
        assert.equal(starts[0].conversation_id, 'conv_code');
        assert.equal(new URL(sockets[0].url).searchParams.get('conversation_id'), 'conv_code', 'UI-Wechsel waehrend REST darf den WS-Chat nicht umhaengen');
    } finally { s.client.stopCall(); }
});

test('Neues Gespraech uebernimmt die neue Chatauswahl statt der alten Bindung', async () => {
    const starts=[], sockets=[];
    const s = sprachClient({ state: { conversationId: 'conv_code' },
        fetch: async (url,opts) => { if(url.endsWith('/session/start')) starts.push(JSON.parse(opts.body));
            return {ok:true,json:async()=>({session_id:'synthetisch-'+starts.length})}; },
        WebSocket: class { constructor(url){this.url=url;this.readyState=1;sockets.push(this);} send(){} close(){} }
    });
    try {
        await s.client.startCall(); s.client.stopCall();
        s.sandbox.state.conversationId='conv_main';
        await s.client.startCall();
        assert.deepEqual(starts.map(s=>s.conversation_id), ['conv_code','conv_main']);
        assert.equal(new URL(sockets.at(-1).url).searchParams.get('conversation_id'),'conv_main');
    } finally { s.client.stopCall(); }
});

test('Reconnect bindet die Sitzung weiter an denselben Chat', () => {
    const timers=[], sockets=[];
    const s=sprachClient({ state:{conversationId:'conv_code'},
        setTimeout: fn=>{timers.push(fn);return timers.length;}, clearTimeout(){},
        WebSocket:class {constructor(url){this.url=url;this.readyState=1;sockets.push(this);}send(){}close(){}}
    });
    s.client.isCallActive=true;
    s.client.connect('synthetisch-reconnect','conv_code');
    s.sandbox.state.conversationId='conv_main';
    sockets[0].onclose();
    assert.ok(timers.length>0);
    timers.at(-1)();
    assert.equal(new URL(sockets.at(-1).url).searchParams.get('conversation_id'),'conv_code');
    s.client.stopCall();
});

test('Sprachblasen einer anderen Sitzung werden nicht in den sichtbaren Chat gemischt', () => {
    const src=fs.readFileSync(path.join(__dirname,'../app.js'),'utf8');
    const binding=src.match(/window\.liveVoiceClient\.onChatMessage = \(msg\) => \{[\s\S]*?\n    \};/);
    assert.ok(binding,'Live-Chat-Bindung vorhanden');
    const seen=[];
    const s={state:{conversationId:'conv_code'},window:{liveVoiceClient:{_gebundenerChat:'conv_main'}},
        addMessage:(...args)=>{seen.push(args);return null;},document:{createElement(){return {};}}};
    vm.runInNewContext(binding[0],s);
    s.window.liveVoiceClient.onChatMessage({message_id:'synthetisch-anders',conversation_id:'conv_main',content:'Synthetische Antwort.',role:'assistant',ui:{typ:'sprache'}});
    assert.equal(seen.length,0,'Die sichtbare Chatauswahl bestimmt den Render-Zielchat');
});
