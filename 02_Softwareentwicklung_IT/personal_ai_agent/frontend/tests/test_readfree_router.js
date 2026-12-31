const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const src = require('node:fs').readFileSync(__dirname + '/../readfree.js', 'utf8');
test('Nur nach Bestätigung, seitenweise, kein Folgeauftrag nach Stopp', async () => {
    const nodes = {}, calls = [], audio = [];
    const node = () => ({append(){}, replaceChildren(){}, querySelector(){}, classList:{add(){}}, scrollIntoView(){}});
    const document = {getElementById:id=>nodes[id]??=node(),createElement:node};
    const window = {confirm:()=>false};
    const fetch = async (url,opt) => {
        if (url.endsWith('/lokal')) return {ok:true,json:async()=>({abschnitte:[
            {id:'a',text:'Ein',seite:1},{id:'b',text:'Test',seite:1},{id:'c',text:'Weiter',seite:2}]})};
        calls.push(JSON.parse(opt.body));
        return {ok:true,blob:async()=>new Blob(['test'])};
    };
    class Audio { play(){audio.push(this);} pause(){} }
    vm.runInNewContext(src,{window,document,fetch,Audio,URL,AbortController});
    const wait = () => new Promise(ok=>setImmediate(ok));
    nodes['rf-datei'].onchange({target:{files:[{size:12}]}});
    await wait();
    nodes['rf-router'].onclick();
    assert.equal(calls.length,0);
    window.confirm=()=>true;
    nodes['rf-router'].onclick();
    await wait();
    assert.deepEqual(calls,[{text:'Ein Test'}]);
    const spaet = audio[0].onended;
    nodes['rf-stopp'].onclick();
    spaet();
    assert.equal(calls.length,1);
    nodes['rf-router'].onclick();
    await wait();
    audio[1].onended();
    await wait();
    assert.deepEqual(calls[2],{text:'Weiter'});
    audio[2].onended();
    assert.equal(nodes['rf-status'].textContent,'Zu Ende gelesen.');
});
