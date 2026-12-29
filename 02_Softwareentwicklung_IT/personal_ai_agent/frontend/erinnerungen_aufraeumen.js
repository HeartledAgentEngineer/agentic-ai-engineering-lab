// Erinnerungen aufräumen (Issue #652): Vorschlag ansehen, Auswahl in den Papierkorb legen, wieder zurückholen.
// Der Server schlägt nur vor; bewegt wird allein, was hier angehakt ist. Endgültig gelöscht wird nichts.
(function () {
    'use strict';
    const flaeche = document.getElementById('memory-aufraeumen');
    const liste = document.getElementById('memory-list');
    const hinweis = document.getElementById('memory-hint');
    if (!flaeche || !liste || !hinweis) return;
    const GRUENDE = { doppelt: 'doppelt', termin_vorbei: 'Termin vorbei', belanglos: 'wohl nicht mehr wichtig' };

    async function api(pfad, koerper) {
        const optionen = koerper === undefined ? {} : {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(koerper),
        };
        const res = await fetch(`${API_BASE}/api/memory/${pfad}`, optionen);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    }

    function knopf(text, aktion) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'sheet-refresh';
        b.textContent = text;
        b.addEventListener('click', async () => {
            b.disabled = true;
            try {
                await aktion();
            } catch (err) {
                hinweis.textContent = `Das hat nicht geklappt (${err.message}). Es wurde nichts verändert.`;
            } finally {
                b.disabled = false;
            }
        });
        return b;
    }

    function start() {
        liste.hidden = false;
        flaeche.replaceChildren(knopf('Aufräumen vorschlagen', vorschlagen), knopf('Papierkorb', papierkorb));
    }

    /** Orbi räumt nachts selbst auf (Issue #814); hier steht, wie viel es war. */
    async function nachtZeigen() {
        const n = await api('nacht').catch(() => ({}));
        const g = n.nachgedacht || {};
        if ((!n.tag && !g.tag) || liste.hidden) return;     // Auswahl offen: nicht stören
        const tag = iso => iso.split('-').reverse().join('.');
        const zeile = document.createElement('p');
        zeile.className = 'memory-nacht';
        zeile.textContent = [
            g.tag && `Nachgedacht am ${tag(g.tag)}: ${g.gelernt} gelernt, ${g.abgeloest} Überholtes abgelöst.`
                + (g.kosten_usd ? ` Kosten: ${(g.kosten_usd * 100).toFixed(2).replace('.', ',')} US-Cent.` : ''),
            n.tag && `Selbst aufgeräumt am ${tag(n.tag)}: ${n.verschoben} in den Papierkorb gelegt.`
                + (n.noch_offen ? ` ${n.noch_offen} folgen in der nächsten Nacht.` : '')
                + (n.unbeurteilt ? ` ${n.unbeurteilt} noch nicht beurteilt.` : ''),
        ].filter(Boolean).join(' ');
        start();
        flaeche.append(zeile);
    }

    /** Auswahlliste mit Haken; ``fertig`` bekommt die Kennungen der angehakten Einträge. */
    function auswahl(eintraege, angehakt, beschriftung, fertig) {
        liste.hidden = true;
        const haken = [];
        const zeilen = eintraege.map(e => {
            const zeile = document.createElement('label');
            zeile.className = 'memory-wahl';
            const box = document.createElement('input');
            box.type = 'checkbox';
            box.checked = angehakt;
            haken.push([box, e.id]);
            const text = document.createElement('span');
            text.textContent = e.content + (e.grund ? ` · ${GRUENDE[e.grund] || e.grund}` : '');
            zeile.append(box, text);
            return zeile;
        });
        const ab = knopf(beschriftung, async () => {
            const ids = haken.filter(([box]) => box.checked).map(([, id]) => id);
            if (!ids.length) { hinweis.textContent = 'Nichts angehakt.'; return; }
            const satz = await fertig(ids);
            start();
            await zeichneErinnerungen();
            hinweis.textContent = `${satz} ${hinweis.textContent}`;
        });
        flaeche.replaceChildren(...zeilen, ab, knopf('Zurück', async () => { start(); await zeichneErinnerungen(); }));
    }

    async function vorschlagen() {
        hinweis.textContent = 'Orbi sieht die Erinnerungen durch. Das kann eine Minute dauern …';
        const daten = await api('aufraeumen', {});
        const rest = daten.unbeurteilt ? ` ${daten.unbeurteilt} konnte Orbi gerade nicht beurteilen.` : '';
        if (!daten.vorschlaege.length) { hinweis.textContent = `Nichts zum Aufräumen gefunden.${rest}`; return; }
        auswahl(daten.vorschlaege, true, 'Angehakte in den Papierkorb', async ids =>
            `${(await api('papierkorb', { ids })).verschoben} in den Papierkorb gelegt.`);
        hinweis.textContent = `${daten.vorschlaege.length} von ${daten.gesamt} könnten weg.${rest} `
            + 'Nimm den Haken weg, wo Orbi sich irrt.';
    }

    async function papierkorb() {
        const { eintraege } = await api('papierkorb');
        if (!eintraege.length) { hinweis.textContent = 'Der Papierkorb ist leer.'; return; }
        auswahl(eintraege, false, 'Angehakte zurückholen', async ids =>
            `${(await api('papierkorb/zurueck', { ids })).zurueckgeholt} zurückgeholt.`);
        hinweis.textContent = `${eintraege.length} im Papierkorb. Orbi benutzt sie nicht mehr.`;
    }

    document.getElementById('gedaechtnis-btn')?.addEventListener('click', () => { start(); return nachtZeigen(); });
    start();
}());
