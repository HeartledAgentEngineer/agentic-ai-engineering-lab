const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {test}=require('node:test');
const support={__dirname,console,Buffer,URLSearchParams,setTimeout,clearTimeout,setInterval,clearInterval,
 require:id=>id==='node:test'?{test(){}}:require(id)};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'test_orbi_sprachchat.js'),'utf8')+
 '\nthis.h={baueSandbox,ladeAktionen};',support);
function aktionen(){
 const tabs=[],navigation=[];
 const sandbox=support.h.baueSandbox({window:{appAktiviereTab:(...a)=>tabs.push(a),alltagSprachNavigation:p=>{navigation.push(JSON.parse(JSON.stringify(p)));return true;}}});
 support.h.ladeAktionen(sandbox);
 return{sandbox,tabs,navigation};
}
test('Schlaf von gestern delegiert nur erlaubte Navigation an den Alltag',async()=>{
 const s=aktionen();
 const ok=await s.sandbox.appAktionAusfuehren({aktion:'tab_oeffnen',parameter:{ziel:'alltag',bereich:'schlaf',tag_offset:-1}});
 assert.equal(ok,true);
 assert.equal(s.tabs.length,1);
 assert.equal(s.tabs[0][0],'alltag');
 assert.equal(s.tabs[0][1]?.ohneInit,true,'Datumsnavigation darf nicht zusaetzlich die alte Standardansicht laden');
 assert.deepEqual(s.navigation,[{bereich:'schlaf',tag_offset:-1}]);
});
test('Ungueltige Datumsnavigation aendert keine Ansicht',async()=>{
 for(const parameter of [{ziel:'alltag',bereich:'unbekannt',tag_offset:-1},{ziel:'alltag',bereich:'schlaf',tag_offset:-999},{ziel:'erzaehlen',bereich:'schlaf',tag_offset:-1}]){
  const s=aktionen();
  assert.equal(await s.sandbox.appAktionAusfuehren({aktion:'tab_oeffnen',parameter}),false);
  assert.equal(s.tabs.length,0);assert.equal(s.navigation.length,0);
 }
});
test('Telefonmodus navigiert auch bei Schlaf-Datumsbefehlen nicht',async()=>{
 const s=aktionen();s.sandbox.window.liveVoiceClient={carMode:true,isCallActive:true};
 assert.equal(await s.sandbox.appAktionAusfuehren({aktion:'tab_oeffnen',parameter:{ziel:'alltag',bereich:'schlaf',tag_offset:-1}}),false);
 assert.equal(s.tabs.length,0);assert.equal(s.navigation.length,0);
});
function alltag(heute){
 const src=fs.readFileSync(path.join(__dirname,'../alltag.js'),'utf8');
 const fn=src.match(/function alltagSprachNavigation\s*\([^]*?\n    \}/);
 assert.ok(fn,'Alltag hat einen eigenen lesenden Navigationseinstieg');
 assert.match(src,/window\.alltagSprachNavigation\s*=\s*alltagSprachNavigation/,'Der Einstieg wird fuer die Sprachsteuerung exportiert');
 const calls=[];const zustand={datum:'2025-01-01',schlafDatum:'2025-02-01',ansicht:'woche'};
 const sandbox={window:{},zustand,Date,_heute:()=>heute,oeffnen:x=>calls.push(['oeffnen',x]),
  unterreiterZeigen:x=>calls.push(['unterreiter',x]),ansichtZeigen:x=>{zustand.ansicht=x;calls.push(['ansicht',x]);},
  fetch:()=>{throw new Error('Direkter Datenaufruf gehoert nicht in den Navigationseinstieg');}};
 vm.runInNewContext(fn[0]+';this.start=alltagSprachNavigation;',sandbox);
 return{start:sandbox.start,zustand,calls};
}
test('Schlafdatum wird absolut vom heutigen lokalen Kalendertag abgeleitet',()=>{
 for(const[heute,gestern]of[['2026-03-30','2026-03-29'],['2026-10-26','2026-10-25'],['2026-01-01','2025-12-31'],['2024-03-01','2024-02-29']]){
  const s=alltag(heute);assert.equal(s.start({bereich:'schlaf',tag_offset:-1}),true);
  assert.equal(s.zustand.schlafDatum,gestern);assert.equal(s.zustand.ansicht,'tag');
  assert.ok(s.calls.some(x=>x[0]==='unterreiter'&&x[1]==='schlaf'));
  assert.ok(s.calls.some(x=>x[0]==='oeffnen'&&x[1]===false));
 }
});
test('Alltag-Navigation lehnt unbekannte Bereiche und Versatzwerte vor Zustandsaenderung ab',()=>{
 for(const opts of[{bereich:'unbekannt',tag_offset:-1},{bereich:'schlaf',tag_offset:-8}]){
  const s=alltag('2026-03-30'),before=JSON.stringify(s.zustand);
  assert.equal(s.start(opts),false);assert.equal(JSON.stringify(s.zustand),before);assert.equal(s.calls.length,0);
 }
});
