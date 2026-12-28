// Concertify im Agenten (Issue #774): Konzerte, Bands und Setlists ansehen, nur lesend.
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
            ? `${kommende.length} kommende Termine · Stand vom ${concertifyDatum(daten.stand)}` : daten.hinweis;
        el('concertify-liste').replaceChildren(...kommende.map(gruppeZeigen));
        el('concertify-frueher').hidden = !vergangene.length;
        el('concertify-frueher-titel').textContent = `Vergangene Konzerte (${vergangene.length})`;
        el('concertify-frueher-liste').replaceChildren(...vergangene.map(gruppeZeigen));
    }

    window.concertifyOeffnen = async function concertifyOeffnen() {
        try {
            const res = await fetch('/api/concertify/konzerte', { credentials: 'same-origin', cache: 'no-store' });
            if (!res.ok) throw new Error(String(res.status));
            daten = await res.json();
            zeigen();
        } catch (e) {
            el('concertify-status').textContent = 'Konzerte gerade nicht ladbar. Bitte Bereich noch einmal öffnen.';
        }
    };
    el('concertify-suche')?.addEventListener('input', () => { if (daten) zeigen(); });
})();
