// Concertify im Agenten (Issues #774, #798): dieselben drei Reiter wie in der Browser-App, nur lesend.
// Reines DOM (textContent), keine externen Adressen.

function concertifyDatum(iso) {
    const [j, m, t] = String(iso).split('-').map(Number);
    const tag = new Date(j, m - 1, t);
    if (!j || Number.isNaN(tag.getTime())) return String(iso);
    return tag.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric' });
}

/** Ein Festivaltag wird ein Eintrag mit allen Bands, ein Konzert bleibt für sich. */
function concertifyGruppieren(konzerte) {
    const gruppen = new Map();
    konzerte.forEach((k, i) => {
        const schluessel = k.festival ? `${k.datum}|${k.festival}` : `einzeln${i}`;
        const da = gruppen.get(schluessel);
        const acts = k.acts.map((a) => ({ ...a, zeit: [k.von, k.bis].filter(Boolean).join('–'), buehne: k.buehne }));
        if (da) da.acts.push(...acts);
        else {
            gruppen.set(schluessel, {
                datum: k.datum, titel: k.festival || k.acts[0].name, festival: !!k.festival, acts,
                ort: [k.ort, k.stadt].filter((s, n, alle) => s && alle.indexOf(s) === n).join(', '),
            });
        }
    });
    return [...gruppen.values()];
}

function concertifyPasst(gruppe, suche) {
    const s = suche.trim().toLowerCase();
    return !s || [gruppe.titel, gruppe.ort, ...gruppe.acts.map((a) => a.name)].some((t) => t.toLowerCase().includes(s));
}

function concertifyLiedText(lied, ausgewertet) {
    const zusatz = [];
    if (lied.zugabe) zusatz.push('Zugabe');
    if (!lied.aus_setlist) zusatz.push('beliebt, nicht aus einer Setlist');
    else if (lied.gespielt && ausgewertet) zusatz.push(`bei ${lied.gespielt} von ${ausgewertet} Konzerten`);
    return lied.titel + (zusatz.length ? ` (${zusatz.join(', ')})` : '');
}

/** Abendreihenfolge wie in der Browser-App: erst das Vorprogramm, zuletzt der Headliner (steht in den Daten vorn). */
function concertifyAbend(konzert) {
    const [headliner, ...support] = konzert.acts;
    return [...support, headliner];
}

/** Öffnet direkt die Spotify-App, ohne fremde Webadresse in der Oberfläche. */
function concertifySpotifyLink(id) {
    return /^[A-Za-z0-9]{10,40}$/.test(id || '') ? `spotify:playlist:${id}` : '';
}

const CONCERTIFY_REITER = ['mix', 'abend', 'playlists'];

(function concertifyEinrichten() {
    const el = (id) => document.getElementById(id);
    const neu = (tag, text, klasse) => {
        const e = document.createElement(tag);
        if (text) e.textContent = text;
        if (klasse) e.className = klasse;
        return e;
    };
    let daten = null;

    function actZeigen(act) {
        const kopf = [act.name, act.zeit, act.buehne].filter(Boolean).join(' · ');
        if (!act.setlist) return neu('p', `${kopf}: noch keine Setlist`, 'concertify-act');
        const d = neu('details', '', 'concertify-act');
        const lieder = neu('ol');
        act.setlist.lieder.forEach((l) => lieder.append(neu('li', concertifyLiedText(l, act.setlist.ausgewertet))));
        d.append(neu('summary', `${kopf} (${act.setlist.lieder.length} Lieder)`), lieder);
        return d;
    }

    function gruppeZeigen(g) {
        const d = neu('details', '', 'concertify-konzert');
        const kopf = neu('summary');
        kopf.append(neu('strong', g.titel), neu('span', [concertifyDatum(g.datum), g.ort].filter(Boolean).join(' · ')));
        if (g.acts.length > 1) kopf.append(neu('span', g.festival ? `${g.acts.length} Bands` : `mit ${g.acts.slice(1).map((a) => a.name).join(', ')}`));
        d.append(kopf, ...g.acts.map(actZeigen));
        return d;
    }

    function zeigen() {
        const suche = el('concertify-suche').value;
        const teile = (liste) => concertifyGruppieren(liste).filter((g) => concertifyPasst(g, suche));
        const kommende = teile(daten.kommende);
        const vergangene = teile(daten.vergangene);
        el('concertify-status').textContent = daten.ok
            ? `${kommende.length} kommende Termine` : daten.hinweis;
        el('concertify-liste').replaceChildren(...kommende.map(gruppeZeigen));
        el('concertify-frueher').hidden = !vergangene.length;
        el('concertify-frueher-titel').textContent = `Vergangene Konzerte (${vergangene.length})`;
        el('concertify-frueher-liste').replaceChildren(...vergangene.map(gruppeZeigen));
    }

    // Reiter „Konzert-Playlist“: ein Konzert waehlen, Lieder in der Reihenfolge des Abends.
    const abende = () => daten.kommende.filter((k) => !k.festival);

    function auswahlFuellen() {
        const wahl = el('concertify-abend-wahl');
        const vorher = wahl.value;
        const leer = neu('option', abende().length ? '— Konzert wählen —' : 'Keine Konzerte gefunden');
        leer.value = '';
        wahl.replaceChildren(leer, ...abende().map((k) => {
            const o = neu('option', [k.acts[0].name, concertifyDatum(k.datum), k.ort].filter(Boolean).join(' · '));
            o.value = `${k.datum}|${k.acts[0].name}`;
            return o;
        }));
        wahl.value = vorher;
        if (wahl.selectedIndex < 0) wahl.value = '';
        abendZeigen();
    }

    function abendZeigen() {
        const wahl = el('concertify-abend-wahl').value;
        const k = abende().find((a) => `${a.datum}|${a.acts[0].name}` === wahl);
        if (!k) return el('concertify-abend').replaceChildren();
        const reihe = concertifyAbend(k);
        const lieder = reihe.reduce((n, a) => n + (a.setlist ? a.setlist.lieder.length : 0), 0);
        const teile = [neu('p', `${lieder} Lieder für diesen Abend`, 'sonos-status')];
        reihe.forEach((act, i) => {
            const karte = neu('section', '', 'concertify-karte');
            karte.append(neu('h3', i === reihe.length - 1 ? 'Headliner' : 'Support'), actZeigen(act));
            karte.querySelector('details')?.setAttribute('open', '');
            teile.push(karte);
        });
        el('concertify-abend').replaceChildren(...teile);
    }

    // Reiter „Meine Playlists“: was mit Concertify angelegt wurde.
    function playlistZeigen(p) {
        const d = neu('details', '', 'concertify-karte');
        const kopf = neu('summary');
        const anzahl = p.bands.reduce((n, b) => n + b.lieder.length, 0);
        kopf.append(neu('strong', p.name), neu('span', `${p.bands.length} ${p.bands.length === 1 ? 'Band' : 'Bands'} · ${anzahl} Lieder · erstellt ${concertifyDatum(p.erstellt)}`));
        d.append(kopf);
        const ziel = concertifySpotifyLink(p.id);
        if (ziel) {
            const a = neu('a', 'In Spotify öffnen', 'concertify-spotify');
            a.href = ziel;
            d.append(a);
        }
        p.bands.forEach((b) => {
            const band = neu('details', '', 'concertify-act');
            const ol = neu('ol');
            b.lieder.forEach((t) => ol.append(neu('li', t)));
            band.append(neu('summary', `${b.name} (${b.lieder.length} Lieder)`), ol);
            d.append(band);
        });
        return d;
    }

    function playlistsZeigen() {
        const liste = daten.playlists || [];
        el('concertify-playlists-status').textContent = liste.length
            ? `${liste.length} mit Concertify erstellte Playlists`
            : 'Noch keine Playlists am Handy. Am PC einmal concertify_aufs_handy.py mit --senden ausführen.';
        el('concertify-playlists-liste').replaceChildren(...liste.map(playlistZeigen));
    }

    function reiterWaehlen(name) {
        CONCERTIFY_REITER.forEach((r) => {
            const aktiv = r === name;
            el(`concertify-tab-${r}`).setAttribute('aria-selected', String(aktiv));
            el(`concertify-bereich-${r}`).hidden = !aktiv;
        });
        el('concertify-inhalt').scrollTop = 0;
    }

    el('concertify-neu')?.addEventListener('click', () => window.concertifyOeffnen());
    window.concertifyOeffnen = async function concertifyOeffnen() {
        const knopf = el('concertify-neu');
        const stand = el('concertify-stand');
        if (knopf.disabled) return;
        knopf.disabled = true;
        stand.textContent = 'PC-Kopie wird geladen …';
        try {
            const res = await fetch('/api/concertify/konzerte', { credentials: 'same-origin', cache: 'no-store' });
            if (!res.ok) throw new Error(String(res.status));
            daten = await res.json();
            zeigen();
            auswahlFuellen();
            playlistsZeigen();
            stand.textContent = daten.ok
                ? (daten.stand ? 'PC-Kopie vom ' + concertifyDatum(daten.stand) : 'PC-Kopie ohne Datumsangabe')
                : 'Keine lesbare PC-Kopie';
        } catch (e) {
            stand.textContent = daten ? 'Laden fehlgeschlagen. Angezeigt wird der bisherige Stand.' : 'Laden fehlgeschlagen. Bitte erneut versuchen.';
        } finally {
            knopf.disabled = false;
        }
    };
    CONCERTIFY_REITER.forEach((r) => el(`concertify-tab-${r}`)?.addEventListener('click', () => reiterWaehlen(r)));
    el('concertify-abend-wahl')?.addEventListener('change', () => { if (daten) abendZeigen(); });
    el('concertify-suche')?.addEventListener('input', () => { if (daten) zeigen(); });
})();
