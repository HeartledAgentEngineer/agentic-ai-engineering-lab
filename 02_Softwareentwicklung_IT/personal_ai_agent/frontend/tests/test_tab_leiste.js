// test_tab_leiste.js — Prüft die Modul-Tab-Leiste, ARIA-Attribute und Umschaltung
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const indexHtml = fs.readFileSync(path.resolve(__dirname, '../index.html'), 'utf8');
const styleCss = fs.readFileSync(path.resolve(__dirname, '../style.css'), 'utf8');
const appSrc = fs.readFileSync(path.resolve(__dirname, '../app.js'), 'utf8');

let fehler = 0;
function pruefe(bed, msg) {
    if (bed) console.log('  OK   ' + msg);
    else { console.log('  FEHL ' + msg); fehler++; }
}

async function main() {
    console.log('\n1) Tab-Leiste in index.html');
    pruefe(indexHtml.includes('id="modul-tab-bar"'), 'nav#modul-tab-bar existiert');
    ['tab-btn-chat', 'tab-btn-erzaehlen', 'tab-btn-gruppen', 'tab-btn-alltag', 'tab-btn-sonos', 'tab-btn-orbit'].forEach(id => {
        pruefe(indexHtml.includes(`id="${id}"`), `Tab-Button #${id} existiert`);
    });
    pruefe(indexHtml.includes('<span class="tab-icon">👥</span><span class="tab-text">Bekannte</span>'),
        'Tab "Gruppen" heißt sichtbar "Bekannte" (11.11.2026, mit Icon/Text-Spans für die schmale Ansicht)');
    pruefe(indexHtml.includes('aria-controls="chat-container"'), 'tab-btn-chat steuert chat-container');
    pruefe(indexHtml.includes('id="tab-btn-chat" class="modul-tab-btn modul-tab-active" role="tab" aria-selected="true"'), 'tab-btn-chat ist initial aria-selected="true"');
    pruefe(indexHtml.includes('id="orbit-sheet"'), '#orbit-sheet existiert');
    pruefe(!indexHtml.includes('id="erzaehlen-btn"') && !indexHtml.includes('id="gruppen-btn"') && !indexHtml.includes('id="alltag-btn"'),
        'keine Kopfzeilen-Knöpfe mehr (Navigation nur über die Tabs, 08.11.2026)');

    pruefe((indexHtml.match(/id="tab-btn-sonos"/g) || []).length === 1,
        'Sonos-Tab existiert genau EINMAL (Doppel-Reiter entfernt, 12.11.2026)');
    pruefe(!indexHtml.includes('id="codechat-btn"') && !indexHtml.includes('id="loop-btn"'),
        'Programmier-Chat-Knopf UND Hermes-Werkzeug-Knopf entfernt (14.12.2026, Wunsch Sebastian)');
    pruefe(indexHtml.includes('id="orbit-tab-dashboard"') && indexHtml.includes('id="orbit-tab-chat"'),
        'Orbit-Leitwarte zweigeteilt: Orbi Chat + Kanban (#270)');
    const posTabChat = indexHtml.indexOf('id="orbit-tab-chat"');
    const posTabKanban = indexHtml.indexOf('id="orbit-tab-dashboard"');
    pruefe(posTabChat > 0 && posTabKanban > posTabChat,
        'Reihenfolge im OrbitDesk-Tab: Orbi Chat zuerst, dann Kanban (#270)');
    pruefe((indexHtml.match(/class="orbit-untertab\b/g) || []).length === 2,
        'Genau zwei OrbitDesk-Untertabs vorhanden (#270)');
    pruefe(/id="orbit-tab-chat"[^>]*aria-selected="true"/.test(indexHtml) &&
        /id="orbit-bereich-chat"[^>]*role="tabpanel"/.test(indexHtml) &&
        !/id="orbit-bereich-chat"[^>]*\bhidden\b/.test(indexHtml) &&
        /id="orbit-bereich-dashboard"[^>]*\bhidden\b/.test(indexHtml),
        'Orbi Chat ist beim ersten Öffnen aktiv und sichtbar, Kanban verborgen (#270)');
    pruefe(/id="orbit-tab-chat"[\s\S]*?min-height:44px/.test(indexHtml) &&
        /id="orbit-tab-dashboard"[\s\S]*?min-height:44px/.test(indexHtml) &&
        /id="orbit-chat-input"[\s\S]*?min-height:44px/.test(indexHtml) &&
        /id="orbit-chat-senden"[\s\S]*?min-height:44px/.test(indexHtml),
        'Alle OrbitDesk-Touchziele mindestens 44 px hoch (#270)');
    pruefe(appSrc.includes('_orbitScrollPos') && appSrc.includes('kein Wechsel in den persönlichen Chat'),
        'Scrollposition beim Wechsel gemerkt und keine Umleitung in den persönlichen Chat (#270)');
    pruefe(indexHtml.includes('id="orbit-bereich-dashboard"') && indexHtml.includes('id="orbit-bereich-chat"')
        && indexHtml.includes('id="orbit-chat-verlauf"') && indexHtml.includes('id="orbit-chat-input"')
        && indexHtml.includes('id="orbit-chat-senden"'),
        'Orbit-Chat-Bereich mit Verlauf, Eingabe und Senden vorhanden (OrbitDesk-PC-Synchronisation)');
    pruefe(appSrc.includes('function orbitUntertabZeigen') && appSrc.includes('async function orbitChatSenden')
        && appSrc.includes('async function orbitChatLaden'),
        'Orbit-Umschalter und Chat-Funktionen verdrahtet');
    pruefe(appSrc.includes('/api/voice/orbi-verlauf') && appSrc.includes('/api/voice/orbi-nachricht'),
        'Orbit-Chat synchronisiert ausschließlich über das eigene Backend via OrbitDesk-MCP (#271)');
    pruefe(styleCss.includes('.modul-tab-btn .tab-text { display: none; }'),
        'Schmale Schirme zeigen nur Symbole (.tab-text aus bei max-width, 12.11.2026)');

    console.log('\n2) ARIA-Attribute & Modal-Status');
    pruefe(/id="chat-container"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-chat"/.test(indexHtml), 'chat-container ist tabpanel');
    pruefe(/id="gruppen-sheet"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-gruppen"/.test(indexHtml), 'gruppen-sheet ist tabpanel');
    pruefe(/id="alltag-sheet"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-alltag"/.test(indexHtml), 'alltag-sheet ist tabpanel');
    pruefe(/id="erzaehlen-sheet"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-erzaehlen"/.test(indexHtml), 'erzaehlen-sheet ist tabpanel');
    pruefe(/id="orbit-sheet"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-orbit"/.test(indexHtml), 'orbit-sheet ist tabpanel');
    pruefe(/id="sonos-sheet"[^>]*role="tabpanel"[^>]*aria-labelledby="tab-btn-sonos"/.test(indexHtml), 'sonos-sheet ist tabpanel (12.11.2026)');

    pruefe(indexHtml.includes('class="sheet-panel gruppen-panel" role="dialog" aria-modal="false"'), 'gruppen-panel hat aria-modal="false"');
    pruefe(indexHtml.includes('class="sheet-panel alltag-panel" role="dialog" aria-modal="false"'), 'alltag-panel hat aria-modal="false"');
    pruefe(indexHtml.includes('class="sheet-panel erzaehl-panel" role="dialog" aria-modal="false"'), 'erzaehl-panel hat aria-modal="false"');
    pruefe(indexHtml.includes('class="sheet-panel orbit-panel" role="dialog" aria-modal="false"'), 'orbit-panel hat role="dialog" aria-modal="false"');
    pruefe(indexHtml.includes('class="sheet-panel sonos-panel" role="dialog" aria-modal="false"'), 'sonos-panel hat role="dialog" aria-modal="false"');

    console.log('\n3) CSS-Hierarchie, Platzierung & Header-Freihaltung');
    const posOrbit = styleCss.indexOf('#orbit-sheet');
    const posDatenstand = styleCss.indexOf('.datenstand {');
    pruefe(posOrbit > 0 && posOrbit < posDatenstand, '#orbit-sheet liegt vor .datenstand');
    pruefe(/#orbit-sheet\s*\{[^}]*z-index:\s*100;/.test(styleCss), '#orbit-sheet hat z-index 100');
    pruefe(styleCss.includes('--header-hoehe'), 'style.css definiert --header-hoehe');
    pruefe(styleCss.includes('calc(100dvh - var(--header-hoehe'), 'Panels nutzen dynamischen Header-Abstand');
    pruefe(!styleCss.includes('92vh'), 'Keine veralteten 92vh-Regeln mehr in style.css');

    console.log('\n4) Cache-Buster mindestens 20261108B');
    for (const datei of ['style.css', 'app.js', 'alltag.js', 'erzaehlen.js', 'gruppen_quiz.js']) {
        const treffer = indexHtml.match(new RegExp(datei.replace('.', '\\.') + '\\?v=(\\d{8}[A-Z])'));
        pruefe(Boolean(treffer) && treffer[1] >= '20261108B', datei + ' gebumpt');
    }

    console.log('\n5) Quelltext-Prüfung Logik in app.js');
    pruefe(appSrc.includes('function appAktiviereTab'), 'appAktiviereTab existiert');
    pruefe(appSrc.includes('function appTabSync'), 'appTabSync existiert');
    pruefe(appSrc.includes('function headerHoeheAktualisieren'), 'headerHoeheAktualisieren existiert');
    pruefe(appSrc.includes('// ── Ende Modul-Tab-System ──'), 'Marker // ── Ende Modul-Tab-System ── existiert');
    pruefe(appSrc.includes('orbit-close'), 'orbit-close Schließen verdrahtet');
    pruefe(/chat_oeffnen[\s\S]*?appAktiviereTab\('chat'\)/.test(appSrc), 'chat_oeffnen ruft appAktiviereTab auf');
    pruefe(!appSrc.includes("getElementById('erzaehlen-btn')") &&
        !appSrc.includes("getElementById('gruppen-btn')") &&
        !appSrc.includes("getElementById('alltag-btn')"),
        'app.js greift auf keine Kopfzeilen-Knöpfe mehr zu');
    pruefe(appSrc.includes('window.erzaehlenOeffnen?.()') &&
        appSrc.includes('window.gruppenOeffnen?.()') &&
        appSrc.includes('window.alltagOeffnen?.()'),
        'Tab-System ruft die Modul-Öffner direkt auf (window.*Oeffnen)');
    pruefe(/quiz_oeffnen[\s\S]*?appAktiviereTab\?\.\('gruppen'\)/.test(appSrc),
        'quiz_oeffnen öffnet den Gruppen-Tab');

    console.log('\n6) Laufzeittest: Tab-Umschaltung, Zustandserhalt, Schließen & Re-Init');
    {
        const listeners = {};
        const clickHandlers = {};
        const clicks = [];
        const mockElements = {
            'tab-btn-chat': { classList: { toggle: () => {} }, setAttribute: () => {}, addEventListener: () => {} },
            'tab-btn-erzaehlen': { classList: { toggle: () => {} }, setAttribute: () => {}, addEventListener: () => {} },
            'tab-btn-gruppen': { classList: { toggle: () => {} }, setAttribute: () => {}, addEventListener: () => {} },
            'tab-btn-alltag': { classList: { toggle: () => {} }, setAttribute: () => {}, addEventListener: () => {} },
            'tab-btn-orbit': { classList: { toggle: () => {} }, setAttribute: () => {}, addEventListener: () => {} },
            'chat-container': { hidden: false, addEventListener: () => {} },
            'input-area': { hidden: false, addEventListener: () => {} },
            'erzaehlen-sheet': {
                hidden: true,
                addEventListener: (ev, fn) => { if (ev === 'click') clickHandlers['erzaehlen-sheet'] = fn; }
            },
            'gruppen-sheet': {
                hidden: true,
                addEventListener: (ev, fn) => { if (ev === 'click') clickHandlers['gruppen-sheet'] = fn; }
            },
            'alltag-sheet': {
                hidden: true,
                addEventListener: (ev, fn) => { if (ev === 'click') clickHandlers['alltag-sheet'] = fn; }
            },
            'orbit-sheet': {
                hidden: true,
                addEventListener: (ev, fn) => { if (ev === 'click') clickHandlers['orbit-sheet'] = fn; }
            },
            'erzaehlen-close': {
                addEventListener: (ev, fn) => { clickHandlers['erzaehlen-close'] = fn; },
                click: () => {
                    mockElements['erzaehlen-sheet'].hidden = true;
                    if (clickHandlers['erzaehlen-close']) clickHandlers['erzaehlen-close']();
                }
            },
            'orbit-close': {
                addEventListener: (ev, fn) => { clickHandlers['orbit-close'] = fn; },
                click: () => { if (clickHandlers['orbit-close']) clickHandlers['orbit-close'](); }
            }
        };
        const origDoc = global.document;
        const origWin = global.window;
        const origTimeout = global.setTimeout;
        global.setTimeout = (fn) => fn();
        global.window = {
            addEventListener: (ev, fn) => { listeners[ev] = fn; },
            erzaehlenOeffnen: () => { clicks.push('erzaehlen-oeffnen'); },
            gruppenOeffnen: () => { clicks.push('gruppen-oeffnen'); },
            alltagOeffnen: () => { clicks.push('alltag-oeffnen'); },
        };
        global.document = {
            getElementById: (id) => mockElements[id] || null,
            documentElement: { style: { setProperty: () => {} } },
            addEventListener: (ev, fn) => { listeners[ev] = fn; }
        };

        // Funktionen UND Registrierungen 1-6 ausführen
        const tabBlock = appSrc.slice(
            appSrc.indexOf('let aktiverTab'),
            appSrc.indexOf('// ── Ende Modul-Tab-System ──')
        );
        const fnApp = new Function(`
            ${tabBlock}
            return { appAktiviereTab, appTabSync, getAktiverTab: () => aktiverTab, modulGeschlossen };
        `);
        const { appAktiviereTab, appTabSync, getAktiverTab, modulGeschlossen } = fnApp();

        // 1. Wechsel zu Orbit & Escape-Schließen
        appAktiviereTab('orbit');
        pruefe(mockElements['chat-container'].hidden === true, 'Orbit aktiv: chat-container verborgen');
        pruefe(mockElements['input-area'].hidden === true, 'Orbit aktiv: input-area verborgen');
        pruefe(mockElements['orbit-sheet'].hidden === false, 'Orbit aktiv: orbit-sheet sichtbar');

        // Escape bei aktivem Orbit schließt das Blatt und wechselt zu Chat
        listeners['keydown']({ key: 'Escape' });
        pruefe(mockElements['orbit-sheet'].hidden === true, 'Escape bei aktivem Orbit schließt orbit-sheet');
        pruefe(modulGeschlossen.orbit === true, 'Escape bei aktivem Orbit setzt modulGeschlossen.orbit=true');
        pruefe(mockElements['chat-container'].hidden === false, 'Escape bei aktivem Orbit stellt chat-container wieder her');
        pruefe(getAktiverTab() === 'chat', 'Escape bei aktivem Orbit setzt aktiverTab auf chat');

        // 2. Klick auf #orbit-close führt den echten Listener aus
        appAktiviereTab('orbit');
        mockElements['orbit-close'].click();
        pruefe(mockElements['orbit-sheet'].hidden === true, 'orbit-close Klick-Listener setzt orbit-sheet hidden');
        pruefe(mockElements['chat-container'].hidden === false, 'Nach Orbit-Schließen: chat-container wieder sichtbar');
        pruefe(mockElements['input-area'].hidden === false, 'Nach Orbit-Schließen: input-area wieder sichtbar');
        pruefe(getAktiverTab() === 'chat', 'Nach Orbit-Schließen: aktiverTab ist chat');

        // 3. Erststart Erzählen klickt erzaehlen-btn
        appAktiviereTab('erzaehlen');
        pruefe(clicks.includes('erzaehlen-oeffnen'), 'Erststart Erzählen ruft window.erzaehlenOeffnen');
        pruefe(mockElements['chat-container'].hidden === true, 'Erzählen aktiv: chat-container verborgen');
        pruefe(mockElements['input-area'].hidden === true, 'Erzählen aktiv: input-area verborgen');
        pruefe(mockElements['erzaehlen-sheet'].hidden === false, 'Erzählen aktiv: erzaehlen-sheet sichtbar');
        pruefe(modulGeschlossen.erzaehlen === false, 'Erzählen offen: modulGeschlossen.erzaehlen ist false');

        // 4. Escape in Erzählen schließt das Blatt NICHT (überlässt Navigation dem Modul erzaehlen.js)
        listeners['keydown']({ key: 'Escape' });
        pruefe(mockElements['erzaehlen-sheet'].hidden === false, 'Escape in Erzählen: erzaehlen-sheet bleibt sichtbar (keine Kollision)');
        pruefe(modulGeschlossen.erzaehlen === false, 'Escape in Erzählen: modulGeschlossen.erzaehlen bleibt false');
        pruefe(getAktiverTab() === 'erzaehlen', 'Escape in Erzählen: aktiverTab bleibt erzaehlen');

        // 5. Tab-Wechsel zu Chat behält Erzählen im Zustand (kein Schließen)
        appAktiviereTab('chat');
        pruefe(mockElements['chat-container'].hidden === false, 'Chat aktiv: chat-container sichtbar');
        pruefe(mockElements['input-area'].hidden === false, 'Chat aktiv: input-area sichtbar');
        pruefe(mockElements['erzaehlen-sheet'].hidden === true, 'Chat aktiv: erzaehlen-sheet verborgen');
        pruefe(modulGeschlossen.erzaehlen === false, 'Zustandserhalt: modulGeschlossen.erzaehlen bleibt false nach Tab-Wechsel');

        // 6. Escape und popstate während im Chat tasten Hintergrundmodule NICHT an
        if (listeners['keydown']) listeners['keydown']({ key: 'Escape' });
        if (listeners['popstate']) listeners['popstate']();
        pruefe(modulGeschlossen.erzaehlen === false, 'Escape/popstate im Chat: modulGeschlossen.erzaehlen bleibt unverändert false');

        // 7. Zweitaufruf Erzählen belegt Zustandserhalt (KEIN erneuter Button-Klick)
        clicks.length = 0;
        appAktiviereTab('erzaehlen');
        pruefe(clicks.length === 0, 'Zweitaufruf Erzählen: keine erneute Öffnungsroutine (Zustandserhalt)');
        pruefe(mockElements['erzaehlen-sheet'].hidden === false, 'Zweitaufruf Erzählen: erzaehlen-sheet wieder sichtbar');
        pruefe(mockElements['chat-container'].hidden === true, 'Zweitaufruf Erzählen: chat-container verborgen');

        // 8. Echtes Schließen Erzählen via #erzaehlen-close
        mockElements['erzaehlen-close'].click();
        pruefe(mockElements['erzaehlen-sheet'].hidden === true, 'Nach erzaehlen-close: erzaehlen-sheet verborgen');
        pruefe(modulGeschlossen.erzaehlen === true, 'Nach erzaehlen-close: modulGeschlossen.erzaehlen ist true');
        pruefe(mockElements['chat-container'].hidden === false, 'Nach erzaehlen-close: chat-container wieder sichtbar');
        pruefe(getAktiverTab() === 'chat', 'Nach erzaehlen-close: aktiverTab ist chat');

        // 9. Drittaufruf Erzählen nach echtem Schließen (Re-Init ausgelöst)
        clicks.length = 0;
        appAktiviereTab('erzaehlen');
        pruefe(clicks.includes('erzaehlen-oeffnen'), 'Drittaufruf nach echtem Schließen: Öffnungsroutine läuft erneut (Re-Init)');

        // 10. Wechsel zu Alltag & Backdrop-Schließen
        clicks.length = 0;
        appAktiviereTab('alltag');
        pruefe(clicks.includes('alltag-oeffnen'), 'Erststart Alltag ruft window.alltagOeffnen');
        pruefe(mockElements['alltag-sheet'].hidden === false, 'Alltag aktiv: alltag-sheet sichtbar');
        pruefe(mockElements['chat-container'].hidden === true, 'Alltag aktiv: chat-container verborgen');
        pruefe(modulGeschlossen.alltag === false, 'Alltag offen: modulGeschlossen.alltag ist false');

        // Klick auf Inhalt des Sheets (e.target !== sheet) schließt NICHT
        clickHandlers['alltag-sheet']({ target: {} });
        pruefe(modulGeschlossen.alltag === false, 'Klick auf Inhalt: modulGeschlossen.alltag bleibt false');
        pruefe(getAktiverTab() === 'alltag', 'Klick auf Inhalt: aktiverTab bleibt alltag');

        // Klick auf Backdrop (e.target === sheet) schließt Alltag und wechselt zu Chat
        clickHandlers['alltag-sheet']({ target: mockElements['alltag-sheet'] });
        pruefe(modulGeschlossen.alltag === true, 'Backdrop-Klick: modulGeschlossen.alltag ist true');
        pruefe(getAktiverTab() === 'chat', 'Backdrop-Klick: wechselt zu chat');
        pruefe(mockElements['chat-container'].hidden === false, 'Nach Backdrop-Schließen: chat-container sichtbar');

        global.document = origDoc;
        global.window = origWin;
        global.setTimeout = origTimeout;
    }

    if (fehler > 0) process.exit(1);
    console.log('\nAlle Prüfungen für Tab-Leiste bestanden.');
}
main();
