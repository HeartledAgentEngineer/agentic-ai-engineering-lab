(() => {
    const panel = document.getElementById('orbit-bereich-dashboard');
    const filter = document.getElementById('kanban-projekt');
    const liste = document.getElementById('kanban-karten');
    const stand = document.getElementById('kanban-stand');
    const neu = document.getElementById('kanban-neu');
    const verlaufListe = document.getElementById('kanban-verlauf');
    const projektListe = document.getElementById('orbit-projekte');
    const hinweisListe = document.getElementById('orbit-hinweise');
    const LAGE = {
        wartet: ['wartet auf dich', '#ffca66'], arbeitet: ['arbeitet', '#7fe0a0'],
        unklar: ['begonnen, gerade kein Agent erkannt', '#9ab'], frei: ['frei', '#9ab']
    };
    let projekte = [];
    let hinweise = [];
    let limits = null;
    let zuletzt = '';
    let karten = [];
    let verlauf = [];
    const offen = {'In Arbeit': true, 'In Prüfung': true, 'Offen': false};
    let zeit = '';
    let sichtbar = false;
    let veraltet = false;

    // Labels und Branches schreiben dasselbe Projekt mit Unterstrich oder Bindestrich.
    const schluessel = projekt => String(projekt).toLowerCase().replaceAll('_', '-');

    function karteBauen(k, zusatz) {
        const karte = document.createElement(k.url ? 'a' : 'div');
        karte.style.cssText = 'display:block;min-height:44px;padding:12px;margin:8px 0;background:#14271e;border-radius:10px;color:inherit;text-decoration:none';
        if (k.url) {
            karte.href = k.url;
            karte.target = '_blank';
            karte.rel = 'noopener noreferrer';
        }
        const quelle = document.createElement('small');
        quelle.textContent = [k.projekt, zusatz, k.nummer ? '#' + k.nummer : ''].filter(Boolean).join(' · ');
        karte.append(quelle, document.createElement('br'), k.titel);
        return karte;
    }

    function zeile(text, stil) {
        const p = document.createElement('div');
        p.textContent = text;
        p.style.cssText = stil || '';
        return p;
    }

    function vor(wert) {
        const min = Math.round((Date.now() - new Date(wert).getTime()) / 60000);
        if (!wert || Number.isNaN(min) || min < 0) return '';
        return min < 1 ? 'gerade eben' : min < 60 ? 'vor ' + min + ' Min.' : min < 1440 ? 'vor ' + Math.floor(min / 60) + ' Std.'
            : 'vor ' + Math.floor(min / 1440) + (min < 2880 ? ' Tag' : ' Tagen');
    }

    function uebersichtAnzeigen() {
        hinweisListe.replaceChildren();
        if (hinweise === null) hinweisListe.append(zeile('Wartende Chats sind gerade nicht lesbar.', 'color:#ffca66'));
        for (const h of hinweise || []) {
            // Liefert OrbitDesk die Limits als Zahlen, wäre derselbe Satz doppelt.
            if (h.art !== 'chat' && limits) continue;
            hinweisListe.append(zeile((h.art === 'chat' ? '💬 ' : '⏳ ') + h.text,
                'padding:10px 12px;margin:8px 0;border-left:3px solid #ffca66;background:#241f10;border-radius:6px'));
        }
        if (limits && limits.length) {
            hinweisListe.append(zeile((veraltet ? 'Letzter Stand · Limits: ' : 'Limits: ') + limits.map(l => l.programm + ' '
                + (l.zustand === 'limit' ? 'voll' + (l.reset ? ' bis ' + new Date(l.reset).toLocaleString('de-DE', {dateStyle: 'short', timeStyle: 'short'}) : '')
                    : l.prozent === null ? 'nicht gemessen' : Math.round(l.prozent) + ' %')).join(' · '), 'margin:8px 0;color:#8a9'));
        }
        projektListe.replaceChildren();
        for (const p of projekte.filter(e => !filter.value || schluessel(e.projekt) === schluessel(filter.value))) {
            const [wort, liveFarbe] = LAGE[p.lage] || LAGE.unklar;
            const farbe = veraltet ? '#9ab' : liveFarbe;
            const karte = document.createElement(p.url ? 'a' : 'div');
            karte.style.cssText = 'display:block;min-height:44px;padding:12px;margin:8px 0;background:#14271e;border-radius:10px;color:inherit;'
                + 'text-decoration:none;border-left:4px solid ' + farbe;
            if (p.url) {
                karte.href = p.url;
                karte.target = '_blank';
                karte.rel = 'noopener noreferrer';
            }
            const kopf = zeile((veraltet ? 'Letzter Stand · ' : '') + p.projekt, 'font-weight:bold');
            karte.append(kopf, zeile([p.agent, wort, vor(p.zeit)].filter(Boolean).join(' · '), 'color:' + farbe));
            if (p.nummer) karte.append(zeile('#' + p.nummer + ' ' + p.titel));
            if (p.worktree) karte.append(zeile('Arbeitsordner: ' + p.worktree, 'overflow-wrap:anywhere'));
            if (p.schritt && p.lage === 'arbeitet' && p.schritt !== wort) karte.append(zeile('Zuletzt: ' + p.schritt));
            if (p.pruefung) karte.append(zeile('Prüfstand: ' + p.pruefung));
            karte.append(zeile(p.offen === 1 ? '1 offene Aufgabe' : p.offen + ' offene Aufgaben', 'color:#8a9;font-size:0.85rem'));
            projektListe.append(karte);
        }
    }

    function verlaufAnzeigen() {
        verlaufListe.replaceChildren();
        const auswahl = verlauf.filter(e => !filter.value || schluessel(e.projekt) === schluessel(filter.value));
        for (const e of auswahl) {
            const zeitpunkt = new Date(e.zeit);
            const wann = Number.isNaN(zeitpunkt.getTime()) ? '' : zeitpunkt.toLocaleString('de-DE', {dateStyle: 'short', timeStyle: 'short'});
            verlaufListe.append(karteBauen(e, wann));
        }
        if (!auswahl.length) verlaufListe.textContent = 'Nichts in den letzten fertigen Arbeiten.';
    }

    function anzeigen() {
        uebersichtAnzeigen();
        verlaufAnzeigen();
        liste.replaceChildren();
        const auswahl = karten.filter(k => !filter.value || k.projekt === filter.value);
        for (const status of Object.keys(offen)) {
            const gruppe = auswahl.filter(k => k.status === status);
            if (!gruppe.length) continue;
            const spalte = document.createElement('details');
            const titel = document.createElement('summary');
            titel.textContent = status + ' (' + gruppe.length + ')';
            titel.style.cssText = 'min-height:44px;line-height:44px;font-weight:bold;cursor:pointer';
            // Ein gewähltes Projekt zeigt alles, die Gesamtliste klappt „Offen“ zu.
            spalte.open = offen[status] || Boolean(filter.value);
            titel.addEventListener('click', () => { if (!filter.value) offen[status] = !spalte.open; });
            spalte.append(titel, ...gruppe.map(k => karteBauen(k, k.repository)));
            liste.append(spalte);
        }
    }

    async function laden(still) {
        if (neu.disabled) return;
        neu.disabled = true;
        if (still !== true) stand.textContent = 'Projekte werden geladen …';
        const meldungen = {
            einrichten: 'Noch keine Verbindung zu OrbitDesk. Öffne am PC in OrbitDesk Einstellungen → Handy. Hinterlege die Adresse und den Handyschlüssel im Agenten.',
            gesperrt: 'Die eingetragene PC-Adresse ist gesperrt. Erlaubt sind nur Adressen im privaten Netz.',
            kein_zugang: 'Dein PC ist erreichbar, aber OrbitDesk lässt dieses Handy noch nicht zu. Öffne am PC in OrbitDesk Einstellungen → Handy und prüfe die Freigabe.',
            schluessel: 'OrbitDesk kennt den hinterlegten Schlüssel nicht. Trag den aktuellen Schlüssel neu ein.',
            offline: 'Dein PC ist gerade nicht erreichbar. Prüf, ob er an ist und OrbitDesk läuft.',
            fehler: 'OrbitDesk hat unverständlich geantwortet. Versuch es gleich noch einmal.'
        };
        try {
            const res = await fetch('/api/voice/pc-kanban', {cache: 'no-store'});
            const daten = res.ok ? await res.json() : {status: 'fehler'};
            if (!['ok', 'veraltet'].includes(daten.status)) {
                veraltet = true;
                if (zuletzt) uebersichtAnzeigen();
                stand.textContent = (meldungen[daten.status] || meldungen.fehler) + zeit;
                return;
            }
            veraltet = daten.status === 'veraltet';
            const {abruf, ...inhalt} = daten;
            zeit = ' · Letzter Abruf ' + new Date(abruf).toLocaleString('de-DE');
            const info = daten.karten.length ? daten.karten.length + (daten.karten.length === 1 ? ' Kanban-Karte' : ' Kanban-Karten') : 'Keine Kanban-Karten';
            stand.textContent = (daten.status === 'veraltet' ? 'Veraltet · ' : '') + info + zeit;
            // Unverändert: nur die Zeiten auffrischen, damit aufgeklappte Gruppen beim Mitlesen stehen bleiben.
            const gleich = JSON.stringify(inhalt) === zuletzt;
            zuletzt = JSON.stringify(inhalt);
            karten = daten.karten;
            verlauf = daten.verlauf || [];
            projekte = daten.projekte || [];
            hinweise = daten.hinweise === undefined ? [] : daten.hinweise;
            limits = daten.limits || null;
            if (gleich) {
                uebersichtAnzeigen();
                return;
            }
            const vorher = filter.value;
            filter.replaceChildren(new Option('Alle Projekte', ''));
            for (const projekt of [...new Set(karten.map(k => k.projekt))].sort()) {
                const anzahl = karten.filter(k => k.projekt === projekt).length;
                filter.add(new Option(projekt + ' (' + anzahl + ')', projekt));
            }
            filter.value = vorher;
            if (filter.selectedIndex < 0) filter.selectedIndex = 0;
            anzeigen();
        } catch {
            veraltet = true;
            stand.textContent = 'Verbindung zur App unterbrochen' + zeit;
            if (zuletzt) uebersichtAnzeigen();
        } finally {
            neu.disabled = false;
        }
    }

    function sichtbarkeit() {
        const jetzt = panel.getClientRects().length > 0;
        if (jetzt && !sichtbar) laden();
        sichtbar = jetzt;
    }

    // Vollstaendige OrbitDesk-Mobilvariante ueber geschuetzten Backend-Proxy (#867)
    const vollBtn = document.getElementById('orbit-vollansicht-btn');
    const vollBox = document.getElementById('orbit-vollansicht-box');
    const vollStatus = document.getElementById('orbit-vollansicht-status');
    const vollFrame = document.getElementById('orbit-vollansicht-frame');
    let vollAktiv = false;

    async function vollansichtUmschalten() {
        if (!vollBtn || !vollBox || !vollStatus || !vollFrame) return;
        vollAktiv = !vollAktiv;
        vollBtn.setAttribute('aria-pressed', vollAktiv ? 'true' : 'false');
        vollBtn.textContent = vollAktiv ? 'Kompaktansicht' : 'OrbitDesk Vollansicht';
        vollBox.hidden = !vollAktiv;
        if (!vollAktiv) {
            vollFrame.hidden = true;
            return;
        }
        vollFrame.hidden = true;
        vollStatus.textContent = 'Prüfe Verbindung zu OrbitDesk auf dem PC …';
        try {
            const res = await fetch('/api/orbitdesk-ui/pruefen', {cache: 'no-store'});
            const daten = await res.json().catch(() => ({}));
            if (res.ok && daten && daten.ok && typeof daten.url === 'string' && daten.url.startsWith('/api/orbitdesk-ui/')) {
                vollStatus.textContent = 'OrbitDesk Mobilansicht verbunden.';
                if (vollFrame.getAttribute('src') !== daten.url) {
                    vollFrame.setAttribute('src', daten.url);
                }
                vollFrame.hidden = false;
            } else {
                vollStatus.textContent = (daten && daten.hinweis) || 'OrbitDesk ist gerade nicht erreichbar.';
            }
        } catch {
            vollStatus.textContent = 'Verbindung zum Backend unterbrochen.';
        }
    }
    if (vollBtn) vollBtn.addEventListener('click', vollansichtUmschalten);
    filter.addEventListener('change', anzeigen);
    neu.addEventListener('click', () => laden());
    setInterval(() => { if (sichtbar && !document.hidden) laden(true); }, 30000);
    new ResizeObserver(sichtbarkeit).observe(panel);
    sichtbarkeit();
})();
