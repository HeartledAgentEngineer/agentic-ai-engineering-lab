// Zurück-Taste in den Bereichen (Issue #591): führt in den Chat statt aus der App.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const lesen = datei => fs.readFileSync(path.join(__dirname, '..', datei), 'utf8');
const quelle = lesen('app.js');
const block = quelle.slice(quelle.indexOf('const modulGeschlossen'), quelle.indexOf('// ── Ende Modul-Tab-System ──'));
const EIGENE = ['gruppen', 'alltag', 'sonos', 'orbit'];
const ALLE = ['erzaehlen', ...EIGENE];

function aufbau() {
    const elemente = {};
    const spaeter = [];
    const lauscher = [];
    const geschlossen = [];
    // Verlauf wie im Browser: back() wirkt erst nach dem laufenden Schritt und meldet sich über popstate
    const verlauf = {
        stapel: [null], stelle: 0, verlassen: false,
        get state() { return this.stapel[this.stelle]; },
        pushState(s) { this.stapel.length = this.stelle + 1; this.stapel.push(s); this.stelle += 1; },
        go(n) { spaeter.push(() => this.gehen(n)); },
        back() { this.go(-1); },
        gehen(n) {
            if (this.stelle + n < 0) { this.verlassen = true; return; }
            this.stelle += n;
            let halt = false;
            const ev = { state: this.state, stopImmediatePropagation() { halt = true; } };
            for (const fn of lauscher) { fn(ev); if (halt) break; }
        },
    };
    function element(id) {
        const klicks = [];
        return elemente[id] = {
            id, hidden: true, open: false, offsetHeight: 0,
            classList: { toggle() {} }, setAttribute() {}, focus() {},
            querySelector: () => null, querySelectorAll: () => [],
            showModal() { this.open = true; }, close() { this.open = false; },
            addEventListener(art, fn) { if (art === 'click') klicks.push(fn); },
            click(ziel) { klicks.forEach(fn => fn({ target: ziel || this })); },
        };
    }
    ['seitenmenue', 'seitenmenue-oeffnen', 'seitenmenue-schliessen', 'modul-tab-bar', 'chat-container', 'input-area',
        'tab-btn-chat'].forEach(element);
    ALLE.forEach(t => [`tab-btn-${t}`, `${t}-sheet`, `${t}-close`].forEach(element));
    const tasten = [];
    const document = {
        getElementById: id => elemente[id] || null,
        addEventListener(art, fn) { if (art === 'keydown') tasten.push(fn); },
        documentElement: { style: { setProperty() {} } },
    };
    const window = { addEventListener(art, fn) { if (art === 'popstate') lauscher.push(fn); } };
    const umgebung = { document, window, history: verlauf, setTimeout: fn => spaeter.push(fn), console };
    vm.runInNewContext("let aktiverTab = 'chat';\n" + block + '\nwindow.aktiv = () => aktiverTab;', umgebung);
    // Module laden nach app.js und räumen beim Schließen selbst auf
    EIGENE.forEach(t => elemente[`${t}-close`].addEventListener('click', () => {
        geschlossen.push(t);
        elemente[`${t}-sheet`].hidden = true;
    }));
    // Erzählen führt eigene Einträge (hier nur die oberste Ebene)
    let erzaehlenOffen = false;
    window.erzaehlenOeffnen = () => { erzaehlenOffen = true; verlauf.pushState({ erzaehlen: 'liste' }); };
    lauscher.push(ev => {
        if (!erzaehlenOffen || ev.state?.erzaehlen) return;
        erzaehlenOffen = false;
        elemente['erzaehlen-sheet'].hidden = true;
    });
    const ruhe = () => { for (let i = 0; spaeter.length; i++) { assert.ok(i < 50, 'Endlosschleife im Verlauf'); spaeter.shift()(); } };
    return {
        elemente, verlauf, geschlossen, window, ruhe,
        aktiv: () => window.aktiv(),
        gehe(t) { window.appAktiviereTab(t); ruhe(); },
        menue(t) { elemente['seitenmenue-oeffnen'].click(); elemente[`tab-btn-${t}`].click(); ruhe(); },
        klick(id) { elemente[id].click(); ruhe(); },
        escape() { tasten.forEach(fn => fn({ key: 'Escape' })); ruhe(); },
        zurueck() { verlauf.back(); ruhe(); },
        imChat() {
            assert.equal(window.aktiv(), 'chat');
            assert.equal(elemente['chat-container'].hidden, false);
            ALLE.forEach(x => assert.equal(elemente[`${x}-sheet`].hidden, true, x + ' ist noch offen'));
            assert.equal(verlauf.verlassen, false, 'die App wurde verlassen');
        },
    };
}

for (const t of EIGENE) {
    for (const weg of ['menue', 'gehe']) {
        const a = aufbau();
        a[weg](t);
        assert.equal(a.aktiv(), t);
        assert.equal(a.elemente[`${t}-sheet`].hidden, false);
        a.zurueck();
        a.imChat();
        assert.deepEqual(a.geschlossen, [t], t + ' räumt beim Zurück nicht auf');
        assert.equal(a.verlauf.stelle, 0, 'leerer Schritt bleibt übrig');
        a.zurueck(); // aus dem Chat beendet Zurück die App wie bisher
        assert.equal(a.verlauf.verlassen, true);
    }
    // Kreuz, Klick daneben und Rückweg über das Menü verlassen nie die App
    for (const zu of [a => a.klick(`${t}-close`), a => a.klick(`${t}-sheet`), a => a.menue('chat')]) {
        const a = aufbau();
        a.menue(t);
        zu(a);
        a.imChat();
        assert.equal(a.verlauf.stelle, 0, t + ': leerer Schritt bleibt übrig');
        a.menue(t); // danach geht es genauso wieder auf
        a.zurueck();
        a.imChat();
    }
    // Zurück bei offenem Menü schließt nur das Menü (#64)
    const a = aufbau();
    a.menue(t);
    a.elemente['seitenmenue-oeffnen'].click();
    a.zurueck();
    assert.equal(a.aktiv(), t);
    assert.equal(a.elemente.seitenmenue.open, false);
    a.zurueck();
    a.imChat();
}
{ // Orbit schließt auch mit Escape
    const a = aufbau();
    a.gehe('orbit');
    a.escape();
    a.imChat();
    assert.equal(a.verlauf.stelle, 0);
}
{ // Von Bereich zu Bereich bleibt es ein einziger Schritt
    const a = aufbau();
    EIGENE.forEach(t => a.menue(t));
    assert.equal(a.verlauf.stelle, 1);
    a.zurueck();
    a.imChat();
    assert.equal(a.verlauf.stelle, 0);
}
{ // Schließen und sofort neu öffnen, bevor der Browser zurückgegangen ist
    const a = aufbau();
    a.gehe('alltag');
    a.elemente['alltag-close'].click();
    a.window.appAktiviereTab('sonos');
    a.ruhe();
    assert.equal(a.aktiv(), 'sonos');
    a.zurueck();
    a.imChat();
}
{ // Erzählen behält seine eigenen Einträge, in beiden Richtungen
    const a = aufbau();
    a.menue('alltag');
    a.menue('erzaehlen');
    a.zurueck();
    a.imChat();
    assert.equal(a.verlauf.stelle, 0);
    const b = aufbau();
    b.menue('erzaehlen');
    b.menue('gruppen');
    b.zurueck();
    b.imChat();
    b.zurueck();
    b.imChat();
}
{ // Ohne Verlauf funktionieren die Bereiche weiter
    const a = aufbau();
    a.verlauf.pushState = () => { throw new Error('gesperrt'); };
    a.gehe('alltag');
    assert.equal(a.aktiv(), 'alltag');
    a.klick('alltag-close');
    a.imChat();
}
{ // Direkter Einstieg (Alltag-Erinnerung, ?alltag=aufnahme) meldet den Bereich ebenfalls an
    const alltag = lesen('alltag.js').replace(/\r\n/g, '\n');
    const anfang = alltag.indexOf('    function oeffnen(mitAufnahme) {');
    const ende = alltag.indexOf('\n    }\n', anfang);
    assert.ok(anfang > 0 && ende > anfang);
    const a = aufbau();
    let aufnahmen = 0;
    const leer = () => {};
    const oeffnen = vm.runInNewContext('(' + alltag.slice(anfang, ende + 6).trim() + ')', {
        window: a.window, el: id => a.elemente[id], zustand: {}, ansichtZeigen: leer, vorgabenLaden: leer,
        aktualisieren: leer, morgenLaden: leer, aufnahmeStarten() { aufnahmen += 1; },
    });
    oeffnen(true);
    a.ruhe();
    assert.equal(a.aktiv(), 'alltag');
    assert.equal(a.elemente['alltag-sheet'].hidden, false);
    assert.equal(aufnahmen, 1);
    a.zurueck();
    a.imChat();
    // Der gewöhnliche Weg über die Navigation öffnet nur einmal
    let laeufe = 0;
    a.window.alltagOeffnen = () => { laeufe += 1; oeffnen(false); };
    a.menue('alltag');
    assert.equal(laeufe, 1);
    assert.equal(a.verlauf.stelle, 1);
    a.zurueck();
    a.imChat();
}
// Der Eintrag gehört allein app.js, sonst ginge es zwei Schritte zurück
assert.doesNotMatch(lesen('alltag.js'), /history\.|popstate/);
console.log('Zurück-Taste in den Bereichen: alle Prüfungen bestanden.');
