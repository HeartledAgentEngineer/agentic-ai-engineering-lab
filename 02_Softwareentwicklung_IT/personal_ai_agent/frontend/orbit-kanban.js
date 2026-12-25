(() => {
    const panel = document.getElementById('orbit-bereich-dashboard');
    const filter = document.getElementById('kanban-projekt');
    const liste = document.getElementById('kanban-karten');
    const stand = document.getElementById('kanban-stand');
    const neu = document.getElementById('kanban-neu');
    let karten = [];
    let zeit = '';
    let sichtbar = false;

    function anzeigen() {
        liste.replaceChildren();
        const auswahl = karten.filter(k => !filter.value || k.projekt === filter.value);
        for (const status of ['In Arbeit', 'In Prüfung', 'Offen', 'Erledigt']) {
            const gruppe = auswahl.filter(k => k.status === status);
            if (!gruppe.length) continue;
            const titel = document.createElement('h3');
            titel.textContent = status + ' (' + gruppe.length + ')';
            liste.append(titel);
            for (const k of gruppe) {
                const karte = document.createElement(k.url ? 'a' : 'div');
                karte.style.cssText = 'display:block;min-height:44px;padding:12px;margin:8px 0;background:#14271e;border-radius:10px;color:inherit';
                if (k.url) {
                    karte.href = k.url;
                    karte.target = '_blank';
                    karte.rel = 'noopener noreferrer';
                }
                const quelle = document.createElement('small');
                quelle.textContent = [k.projekt, k.repository, '#' + k.nummer].filter(Boolean).join(' · ');
                karte.append(quelle, document.createElement('br'), k.titel);
                liste.append(karte);
            }
        }
    }

    async function laden() {
        if (neu.disabled) return;
        neu.disabled = true;
        stand.textContent = 'Aufgaben werden geladen …';
        const meldungen = {
            einrichten: 'PC-Verbindung einrichten', gesperrt: 'PC-Adresse gesperrt',
            offline: 'PC offline', fehler: 'Abruf fehlgeschlagen'
        };
        try {
            const res = await fetch('/api/voice/pc-kanban', {cache: 'no-store'});
            const daten = res.ok ? await res.json() : {status: 'fehler'};
            if (!['ok', 'veraltet'].includes(daten.status)) {
                stand.textContent = (meldungen[daten.status] || meldungen.fehler) + zeit;
                return;
            }
            karten = daten.karten;
            const vorher = filter.value;
            filter.replaceChildren(new Option('Alle Projekte', ''));
            for (const projekt of [...new Set(karten.map(k => k.projekt))].sort()) {
                filter.add(new Option(projekt, projekt));
            }
            filter.value = vorher;
            if (filter.selectedIndex < 0) filter.selectedIndex = 0;
            zeit = ' · Letzter Abruf ' + new Date(daten.abruf).toLocaleString('de-DE');
            const info = karten.length ? karten.length + ' Aufgaben' : 'Keine offenen Aufgaben';
            stand.textContent = (daten.status === 'veraltet' ? 'Veraltet · ' : '') + info + zeit;
            anzeigen();
        } catch {
            stand.textContent = 'Verbindung zur App unterbrochen' + zeit;
        } finally {
            neu.disabled = false;
        }
    }

    function sichtbarkeit() {
        const jetzt = panel.getClientRects().length > 0;
        if (jetzt && !sichtbar) laden();
        sichtbar = jetzt;
    }
    filter.addEventListener('change', anzeigen);
    neu.addEventListener('click', laden);
    new ResizeObserver(sichtbarkeit).observe(panel);
    sichtbarkeit();
})();
