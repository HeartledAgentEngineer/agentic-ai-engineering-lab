const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const elements = {};
const node = () => ({append(){}, replaceChildren(){}, querySelector(){},classList:{add(){}},scrollIntoView(){}});
const document = {getElementById:id=>elements[id]??=node(),createElement:node};
const calls = [];
const window = {};
const fetch = async (url,opt) => {
    calls.push([url,JSON.parse(opt.body)]);
    if (opt.body.includes('Gesperrt')) return {ok:false,status:422,json:async()=>({detail:'Mit Passwort geschützt.'})};
    return {ok:true,json:async()=>url.endsWith('suche') ? [{fileid:8}] : {abschnitte:[{text:'Probe',id:'aa',seite:1}]}};
};
let tab;
vm.runInNewContext(fs.readFileSync(__dirname+'/../readfree.js','utf8'),{document,window,fetch,appAktiviereTab:id=>tab=id});
assert.equal(window.readfreeBefehl('Hallo'),false);
assert.ok(window.readfreeBefehl('Paul, suche PDF Probe'));
setImmediate(()=>{
    assert.equal(tab,'readfree');
    assert.deepEqual(calls,[['/api/readfree/suche',{begriff:'Probe'}],['/api/readfree/cloud',{fileid:8}]]);
    assert.equal(elements['rf-steuerung'].hidden,false);
    let spoken;
    window.HeyReader={stop(){},speak(text){spoken=text;}};
    elements['rf-lesen'].onclick();
    assert.equal(spoken,'Probe');
    window.readfreeBefehl('öffne PDF Gesperrt');
    setImmediate(()=>assert.equal(elements['rf-status'].textContent,'Mit Passwort geschützt.'));
});
