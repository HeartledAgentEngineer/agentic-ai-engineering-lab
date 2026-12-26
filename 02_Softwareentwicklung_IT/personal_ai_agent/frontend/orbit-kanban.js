(() => {
    const panel = document.getElementById('orbit-bereich-dashboard');
    const filter = document.getElementById('kanban-projekt');
    const liste = document.getElementById('kanban-karten');
    const stand = document.getElementById('kanban-stand');
    const neu = document.getElementById('kanban-neu');
    const verlaufListe = document.getElementById('kanban-verlauf');
    let karten = [];
    let verlauf = [];
    const offen = {'In Arbeit': true, 'In Prüfung': true, 'Offen': false};
    let zeit = '';
    let sichtbar = false;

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
            verlauf = daten.verlauf || [];
            const vorher = filter.value;
            filter.replaceChildren(new Option('Alle Projekte', ''));
            for (const projekt of [...new Set(karten.map(k => k.projekt))].sort()) {
                const anzahl = karten.filter(k => k.projekt === projekt).length;
                filter.add(new Option(projekt + ' (' + anzahl + ')', projekt));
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
