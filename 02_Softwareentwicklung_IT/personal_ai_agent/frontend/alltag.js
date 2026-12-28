// Alltagsprotokoll S6 (03.11.2026, Plan .hermes/plans/alltagsprotokoll.md).
//
// Ein Blatt im Agenten: sprechen (startet sofort bei ?alltag=aufnahme aus dem Pop-up) oder über
// den großen Knopf „Tastatur" tippen; POST /api/alltag/eintrag strukturiert und speichert.
// Fehlt etwas, fragt eine Einblendung je Feld nach (überspringbar, PATCH je Antwort).
// Darunter der Tagesablauf mit Ergänzen/Löschen und den Nächten der Uhr. S9: Schlaf nur noch von
// der Uhr (keine Schlafknöpfe), Gefühle nur aus der Ekman-Liste, 🎙 an jedem Textfeld über
// denselben Rekorder wie „Sprechen". Nach jedem Speichern geht der Stand aus
// /api/alltag/offen an die App (window.HeyAgentAlltag, S7). Text nur über textContent.
// S14: Darunter die Woche bis zum gewählten Tag (Stimmungsbalken, Schlaf, Erkenntnisse).
// Test: frontend/tests/test_alltag.js.

const ALLTAG_EREIGNIS_TEXT = {
    schlafen: 'Schlafen gegangen', aufwachen: 'Aufgewacht',
    wach_liegen: 'Wach gelegen', wieder_schlafen: 'Wieder eingeschlafen',
};
const ALLTAG_FELDER = ['stimmung', 'anspannung', 'gefuehle', 'aktivitaet'];
const ALLTAG_FRAGEN = {
    stimmung: 'Wie war deine Stimmung?',
    anspannung: 'Wie angespannt warst du (0–100)?',
    gefuehle: 'Welche Gefühle waren da? Das erste ist das stärkste.',
    aktivitaet: 'Was hast du gemacht?',
};

// ── Rein und testbar ────────────────────────────────────────────────────

/** Kopfzeile aus GET /api/alltag/offen. */
function alltagOffenText(offen) {
    if (!offen || offen.ok !== true) return '';
    if (offen.schlaeft) return 'Du schläfst — keine Erinnerung.';
    const n = offen.offene_stunden;
    if (!n) return 'Alles eingetragen.';
    const ab = alltagUhrzeit(offen.eintrag_ab);
    return n + (n === 1 ? ' Stunde offen' : ' Stunden offen') + (ab ? ' · neuer Eintrag ab ' + ab : '');
}

/** "HH:MM" aus einer ISO-Zeit mit Zeitzone (so, wie sie gespeichert ist). */
function alltagUhrzeit(iso) {
    return typeof iso === 'string' && iso.length >= 16 ? iso.slice(11, 16) : '';
}

/**
 * Zerlegt eine Erkenntnis der Wochenübersicht in Symbol, Titel und Rest.
 * Titel ist der Vorspann bis zum ersten „: “ (höchstens 90 Zeichen), sonst leer.
 * 90, weil der längste Vorspann des Backends (Gefühle nach Nächten) gut 75 Zeichen hat.
 * Das Symbol richtet sich nach dem Thema des Titels (ohne Titel: des ganzen Satzes).
 */
function alltagErkenntnisTeile(text) {
    const satz = typeof text === 'string' ? text : '';
    const stelle = satz.indexOf(': ');
    const mitTitel = stelle > 0 && stelle <= 90;
    const titel = mitTitel ? satz.slice(0, stelle) : '';
    const rest = mitTitel ? satz.slice(stelle + 2) : satz;
    const thema = (titel || satz).toLowerCase();
    const THEMEN = [
        ['📈', ['woche davor']],
        ['💤', ['nickerchen']],
        ['🕒', ['tageszeit']],
        ['💭', ['gefühl']],
        ['😴', ['schlaf', 'nacht', 'nächt', 'aufwach']],
    ];
    const treffer = THEMEN.find(([, worte]) => worte.some((w) => thema.includes(w)));
    return { symbol: treffer ? treffer[0] : '🧩', titel, rest };
}

/** Wochenvergleich zuerst, die übrigen Erkenntnisse in ihrer Folge; die Eingabe bleibt unverändert. */
function alltagErkenntnisFolge(zeilen) {
    if (!Array.isArray(zeilen)) return [];
    const vergleich = (z) => alltagErkenntnisTeile(z).symbol === '📈';
    return [...zeilen.filter(vergleich), ...zeilen.filter((z) => !vergleich(z))];
}

/**
 * Reihenfolge des Tagesablaufs: Nächte oben, Nickerchen nach Uhrzeit zwischen den Einträgen.
 * Ein Eintrag, der vor dem Nickerchen beginnt, steht darüber, auch wenn er es überspannt.
 * Rückgabe: Liste aus {block} und {eintrag}; die Einträge behalten ihre Folge.
 */
function alltagTagesfolge(bloecke, eintraege) {
    const folge = bloecke.filter((b) => !b.nickerchen).map((block) => ({ block }));
    const offen = bloecke.filter((b) => b.nickerchen);
    const beginn = (b) => (b.nacht_zum || '') + 'T' + (b.einschlafen || '');
    for (const eintrag of eintraege) {
        const start = String(eintrag.von || eintrag.zeit || eintrag.bis || '').slice(0, 16);
        while (offen.length && beginn(offen[0]) < start) folge.push({ block: offen.shift() });
        folge.push({ eintrag });
    }
    return folge.concat(offen.map((block) => ({ block })));
}

/** Eine Zeile im Tagesablauf. ``stufen``: {wert: wort} aus /api/alltag/vorgaben. */
function alltagEintragText(e, stufen) {
    if (!e) return '';
    if (e.art === 'schlaf') {
        return alltagUhrzeit(e.zeit) + ' · ' + (ALLTAG_EREIGNIS_TEXT[e.ereignis] || e.ereignis);
    }
    const teile = [alltagUhrzeit(e.von) + '–' + alltagUhrzeit(e.bis)];
    if (e.aktivitaet) teile.push(e.aktivitaet);
    if (e.essen) teile.push('🍽 ' + e.essen);
    if (typeof e.stimmung === 'number' && stufen && stufen[e.stimmung]) teile.push('Stimmung ' + stufen[e.stimmung]);
    if (typeof e.anspannung === 'number') teile.push('Anspannung ' + e.anspannung);
    if (Array.isArray(e.gefuehle) && e.gefuehle.length) teile.push(e.gefuehle.join(', '));
    if (teile.length === 1 && e.originalworte) teile.push('„' + e.originalworte + '"');
    return teile.join(' · ');
}

/** Nacht der Uhr als Zeile. */
function alltagNachtText(n) {
    const min = n && typeof n.schlaf_min === 'number' ? n.schlaf_min : 0;
    return 'Uhr: ' + n.einschlafen + '–' + n.aufwachen + ' · ' + Math.floor(min / 60) + ' Std. ' + (min % 60) + ' Min. Schlaf';
}

/** Block-Zeile für einen Schlafblock (B2). */
function alltagBlockText(b) {
    if (!b) return '';
    if (b.text) return b.text;
    const art = b.nickerchen ? 'Nickerchen am' : 'Nacht zum';
    const datum = b.nacht_zum ? b.nacht_zum.slice(8, 10) + '.' + b.nacht_zum.slice(5, 7) + '.' + b.nacht_zum.slice(0, 4) : '';
    const abschnitte = Array.isArray(b.abschnitte) ? b.abschnitte : [];
    let geschlafen;
    if (abschnitte.length) {
        geschlafen = 'geschlafen ' + abschnitte.map((a) => (a.von_uhr || (a.von ? a.von.substring(11, 16) : '')) + '–' + (a.bis_uhr || (a.bis ? a.bis.substring(11, 16) : ''))).join(', ');
    } else {
        geschlafen = 'geschlafen ' + (b.einschlafen || '') + '–' + (b.aufwachen || '');
    }
    const _dauer = (m) => {
        const min = Math.max(0, Number(m) || 0);
        const std = Math.floor(min / 60);
        const rest = min % 60;
        return std && rest ? std + ' Std. ' + rest + ' Min.' : (std ? std + ' Std.' : rest + ' Min.');
    };
    let res = art + ' ' + datum + ': ' + geschlafen + ' · insgesamt ' + _dauer(b.schlaf_min) + ' Schlaf';
    if (b.phasen_bekannt) {
        res += ' (REM ' + _dauer(b.rem_min) + ', Tief ' + _dauer(b.tief_min) + ', Leicht ' + _dauer(b.leicht_min) + ')';
    }
    const wMin = b.wach_min || 0;
    const wAnzahl = b.wach_phasen || (Array.isArray(b.wachphasen) ? b.wachphasen.length : 0);
    if (wAnzahl > 0 || wMin > 0) {
        const wpWort = wAnzahl === 1 ? '1 Wachphase' : wAnzahl + ' Wachphasen';
        res += ' · ' + wpWort + ', ' + _dauer(wMin) + ' wach';
    }
    return res;
}

/**
 * Letzte Nacht gegenüber dem eigenen Schnitt (GET /api/alltag/tag → nacht_vergleich).
 * Unter 10 Min. Unterschied: „etwa wie“. Ohne Vergleich leer.
 */
function alltagNachtVergleichText(v) {
    if (!v || typeof v.unterschied_min !== 'number' || typeof v.schnitt_min !== 'number') return '';
    const dauer = (m) => {
        const min = Math.max(0, Math.round(Math.abs(m)));
        const std = Math.floor(min / 60);
        const rest = min % 60;
        return std && rest ? std + ' Std. ' + rest + ' Min.' : (std ? std + ' Std.' : rest + ' Min.');
    };
    const bezug = 'dein Schnitt der letzten ' + v.naechte + ' Nächte (' + dauer(v.schnitt_min) + ')';
    if (Math.abs(v.unterschied_min) < 10) return 'etwa wie ' + bezug;
    return dauer(v.unterschied_min) + (v.unterschied_min < 0 ? ' weniger als ' : ' mehr als ') + bezug;
}

/** Text einer Wachphase (B3). */
function alltagWachphaseText(wp) {
    if (!wp) return '';
    const von = wp.von_uhr || (wp.von ? wp.von.substring(11, 16) : '');
    const bis = wp.bis_uhr || (wp.bis ? wp.bis.substring(11, 16) : '');
    const min = typeof wp.minuten === 'number' ? wp.minuten : 0;
    if (wp.quelle_wechselt) {
        return 'Lücke ' + von + '–' + bis + ' (Quelle wechselt — evtl. nicht wach) · ' + min + ' Min.';
    }
    return 'wach ' + von + '–' + bis + ' · ' + min + ' Min.';
}

/** Text des Aktionsknopfs an einer Wachphase (B3). */
function alltagWachphaseKnopfText(hatEintrag) {
    return hatEintrag ? 'Ändern' : 'Was hast du da gemacht?';
}

/** Grafische Visualisierung eines Schlafblocks: Hypnogramm & Phasen-Kacheln. */
function alltagSchlafGrafik(block) {
    const wrap = document.createElement('div');
    wrap.className = 'alltag-schlaf-grafik';
    if (!block) return wrap;

    const _dauer = (m) => {
        const min = Math.max(0, Number(m) || 0);
        const std = Math.floor(min / 60);
        const rest = min % 60;
        return std && rest ? std + ' Std. ' + rest + ' Min.' : (std ? std + ' Std.' : rest + ' Min.');
    };

    // 1. Kopfzeile mit Dauer & Zeitspanne
    const kopf = document.createElement('div');
    kopf.className = 'alltag-schlaf-kopf';
    const vonBis = (block.einschlafen || '') + '–' + (block.aufwachen || '');
    kopf.textContent = 'Schlafdauer ' + _dauer(block.schlaf_min) + ' (' + vonBis + ')';
    wrap.appendChild(kopf);

    // 2. Timeline (Hypnogramm)
    const timeline = document.createElement('div');
    timeline.className = 'alltag-schlaf-timeline';

    const phasen = Array.isArray(block.phasen) ? block.phasen : [];
    const dauerMin = Math.max(1, block.dauer_min || 1);

    for (const p of phasen) {
        const seg = document.createElement('div');
        const stufe = p.stufe || 'schlafend';
        seg.className = 'alltag-schlaf-segment alltag-phase-' + stufe;
        const pMin = Math.max(0, Number(p.minuten) || 0);
        const bPct = (pMin / dauerMin) * 100;
        seg.style.width = bPct + '%';

        const stufeText = stufe.charAt(0).toUpperCase() + stufe.slice(1);
        const segInfo = (p.von_uhr || '') + '–' + (p.bis_uhr || '') + ': ' + _dauer(pMin) + ' ' + stufeText;
        seg.title = segInfo;
        seg.setAttribute('aria-label', segInfo);
        timeline.appendChild(seg);
    }
    wrap.appendChild(timeline);

    // 3. Zeitachse
    const achse = document.createElement('div');
    achse.className = 'alltag-schlaf-achse';
    const achseStart = document.createElement('span');
    achseStart.className = 'alltag-schlaf-achse-start';
    achseStart.textContent = block.einschlafen || '';
    const achseEnde = document.createElement('span');
    achseEnde.className = 'alltag-schlaf-achse-ende';
    achseEnde.textContent = block.aufwachen || '';
    achse.append(achseStart, achseEnde);
    wrap.appendChild(achse);

    // 4. Kacheln (Summary)
    const kacheln = document.createElement('div');
    kacheln.className = 'alltag-schlaf-kacheln';

    const kachelBauen = (cls, titel, wert, subtext) => {
        const k = document.createElement('div');
        k.className = 'alltag-schlaf-kachel ' + cls;
        const t = document.createElement('span');
        t.className = 'alltag-kachel-titel';
        t.textContent = titel;
        const w = document.createElement('span');
        w.className = 'alltag-kachel-wert';
        w.textContent = wert;
        k.append(t, w);
        if (subtext) {
            const s = document.createElement('span');
            s.className = 'alltag-kachel-sub';
            s.textContent = subtext;
            k.appendChild(s);
        }
        return k;
    };

    if (block.phasen_bekannt && block.phasen_summe > 0) {
        const pSumme = block.phasen_summe;
        const tiefPct = Math.round(((block.tief_min || 0) / pSumme) * 100);
        const remPct = Math.round(((block.rem_min || 0) / pSumme) * 100);
        const leichtPct = Math.round(((block.leicht_min || 0) / pSumme) * 100);

        kacheln.appendChild(kachelBauen('alltag-kachel-tief', 'Tiefschlaf', _dauer(block.tief_min), tiefPct + ' %'));
        kacheln.appendChild(kachelBauen('alltag-kachel-rem', 'REM-Schlaf', _dauer(block.rem_min), remPct + ' %'));
        kacheln.appendChild(kachelBauen('alltag-kachel-leicht', 'Leichtschlaf', _dauer(block.leicht_min), leichtPct + ' %'));

        const wAnzahl = block.wach_phasen || (Array.isArray(block.wachphasen) ? block.wachphasen.length : 0);
        const wWort = wAnzahl === 1 ? '1 Wachphase' : wAnzahl + ' Wachphasen';
        let wachSub = wWort;
        if (block.wach_min_lueckenhaft > 0) {
            wachSub += ' (+ ' + _dauer(block.wach_min_lueckenhaft) + ' unvollst.)';
        }
        kacheln.appendChild(kachelBauen('alltag-kachel-wach', 'Wachzeit', _dauer(block.wach_min), wachSub));
    } else {
        const abschnitte = Array.isArray(block.abschnitte) ? block.abschnitte.length : 1;
        const aWort = abschnitte === 1 ? '1 Abschnitt' : abschnitte + ' Abschnitte';
        kacheln.appendChild(kachelBauen('alltag-kachel-schlafend', 'Gesamtschlaf', _dauer(block.schlaf_min), aWort));

        let wachSub = 'keine Phasenaufzeichnung';
        if (block.wach_min_lueckenhaft > 0) {
            wachSub = '+ ' + _dauer(block.wach_min_lueckenhaft) + ' unvollst. · ' + wachSub;
        }
        kacheln.appendChild(kachelBauen('alltag-kachel-wach', 'Wachzeit', _dauer(block.wach_min), wachSub));
    }
    wrap.appendChild(kacheln);

    return wrap;
}

/** Fehlende Felder in fester Reihenfolge der Rückfragen. */
function alltagRueckfragen(fehlt) {
    const liste = Array.isArray(fehlt) ? fehlt : [];
    return ['stimmung', 'anspannung', 'gefuehle', 'aktivitaet'].filter((f) => liste.includes(f));
}

/** Gewählte Grundgefühle, nur aus ``erlaubt`` (Ekman, /api/alltag/vorgaben), ohne Doppelte. */
function alltagGefuehle(gewaehlt, erlaubt) {
    const liste = Array.isArray(erlaubt) ? erlaubt : [];
    const erg = [];
    for (const g of gewaehlt || []) {
        if (liste.includes(g) && !erg.includes(g)) erg.push(g);
    }
    return erg;
}

/** Diktierten Text an ein Feld anhängen. */
function alltagAnhaengen(alt, neu) {
    const a = String(alt || '').trim();
    const n = String(neu || '').trim();
    return a && n ? a + ' ' + n : (a || n);
}

/** Meldung nach POST /api/alltag/eintrag. */
function alltagAntwortText(antwort) {
    if (!antwort) return 'Nicht gespeichert — bitte noch einmal.';
    if (antwort.ok !== true) {
        return (antwort.grund || 'Nicht erkannt.') + (antwort.eintrag ? ' Deine Worte sind gesichert.' : '');
    }
    const n = Array.isArray(antwort.fehlt) ? antwort.fehlt.length : 0;
    if (!n) return 'Eingetragen.';
    return 'Eingetragen — ' + (n === 1 ? 'eine Frage' : n + ' Fragen') + ' noch.';
}

// ── Wochenübersicht (S14, GET /api/alltag/woche) ─────────────────────────

/** Schlafminuten als „7:20"; ohne Nacht ein Strich. */
function alltagSchlafKurz(min) {
    if (typeof min !== 'number') return '–';
    return Math.floor(min / 60) + ':' + String(min % 60).padStart(2, '0');
}

/** Breite des Stimmungsbalkens in Prozent (1 → 8, 5 → 100); ohne Stimmung 0. */
function alltagStimmungProzent(stimmung) {
    if (typeof stimmung !== 'number') return 0;
    const s = Math.min(5, Math.max(1, stimmung));
    return Math.round(8 + (s - 1) / 4 * 92);
}

/** Zahl mit deutschem Komma. */
function alltagKomma(wert) {
    return String(wert).replace('.', ',');
}

/** „Di 03.11." */
/** Dateiname des Berichts (12.11.2026): alltagsbericht-7-tage-2026-11-12.html */
function alltagBerichtName(tage, datum) {
    const d = String(datum || '').trim() || 'heute';
    return 'alltagsbericht-' + Number(tage) + '-tage-' + d + '.html';
}

function alltagWochenTagText(t) {
    return t.wochentag + ' ' + t.datum.slice(8, 10) + '.' + t.datum.slice(5, 7) + '.';
}

/** Werte eines Tages in der Wochenzeile. */
function alltagWochenWerte(t) {
    const teile = [];
    if (typeof t.stimmung === 'number') teile.push('Stimmung ' + alltagKomma(t.stimmung));
    if (typeof t.schlaf_min === 'number') teile.push(alltagSchlafKurz(t.schlaf_min) + ' Std. Schlaf');
    if (t.eintraege) teile.push(t.eintraege + (t.eintraege === 1 ? ' Eintrag' : ' Einträge'));
    if (t.mahlzeiten) teile.push(t.mahlzeiten + (t.mahlzeiten === 1 ? ' Mahlzeit' : ' Mahlzeiten'));
    return teile.length ? teile.join(' · ') : 'Nichts eingetragen';
}

/** Schnittzeile der Woche; leer, wenn es keine Werte gibt. */
function alltagWochenSchnittText(s) {
    if (!s) return '';
    const teile = [];
    if (typeof s.stimmung === 'number') teile.push('Stimmung ' + alltagKomma(s.stimmung));
    if (typeof s.anspannung === 'number') teile.push('Anspannung ' + Math.round(s.anspannung));
    if (typeof s.schlaf_min === 'number') teile.push(alltagSchlafKurz(s.schlaf_min) + ' Std. Schlaf');
    return teile.length ? 'Im Schnitt: ' + teile.join(' · ') : '';
}

/** Öffnet das Pop-up der App die Seite mit ?alltag=aufnahme? */
function alltagAufnahmeGewuenscht(suche) {
    try { return new URLSearchParams(suche || '').get('alltag') === 'aufnahme'; } catch (_) { return false; }
}

// ── Mikrofon (AudioWorklet wie app.js) ──────────────────────────────────

/** Mikrofon + AudioWorklet öffnen. Scheitert ein Schritt, wird das schon Geöffnete wieder
 *  freigegeben und der Fehler weitergereicht — sonst bliebe das Mikrofon an (Hermes S9 R2). */
async function alltagMikrofonOeffnen(medien, AudioKontext, WorkletKnoten) {
    let strom = null;
    let ctx = null;
    try {
        strom = await medien.getUserMedia({ audio: { channelCount: 1 } });
        ctx = new AudioKontext();
        if (ctx.state === 'suspended') await ctx.resume();
        await ctx.audioWorklet.addModule('pcm-recorder.js');
        const quelle = ctx.createMediaStreamSource(strom);
        const knoten = new WorkletKnoten(ctx, 'pcm-recorder');
        const stuecke = [];
        knoten.port.onmessage = (ev) => stuecke.push(ev.data);
        quelle.connect(knoten);
        knoten.connect(ctx.destination);
        return { strom, ctx, quelle, knoten, stuecke };
    } catch (err) {
        alltagMikrofonSchliessen({ strom, ctx });
        throw err;
    }
}

/** Alles freigeben, was ``alltagMikrofonOeffnen`` geöffnet hat (auch teilweise). */
function alltagMikrofonSchliessen(a) {
    if (!a) return;
    try { if (a.knoten) { a.knoten.port.onmessage = null; a.knoten.disconnect(); } } catch (_) {}
    try { if (a.quelle) a.quelle.disconnect(); } catch (_) {}
    try { if (a.ctx) a.ctx.close(); } catch (_) {}
    try { if (a.strom) a.strom.getTracks().forEach((t) => t.stop()); } catch (_) {}
}

// ── API ─────────────────────────────────────────────────────────────────

/** Satz eintragen; Antwort des Backends oder null bei Netzfehler. */
async function alltagSenden(text, quelle, von, bis, nachtrag) {
    // Zwei Versuche (12.11.2026): morgens startet das Backend in Termux oft
    // gerade erst — der erste Griff ins Leere soll den Eintrag NICHT kosten.
    const body = { text: text, quelle: quelle };
    if (von && bis) {
        body.von = von;
        body.bis = bis;
    }
    // Nachtragen (15.11.2026): auf einem vergangenen Tag reicht der Aufrufer
    // nur das Datum durch — Uhrzeit und Anschluss bestimmt der Server
    // (aktuelle Uhrzeit, Anschluss an den Tag, Ende am Einschlafen).
    // (Diese Funktion liegt AUSSERHALB der IIFE und darf zustand/el nicht anfassen.)
    if (nachtrag && nachtrag.datum) {
        body.datum = nachtrag.datum;
    }
    for (let versuch = 0; versuch < 2; versuch += 1) {
        try {
            const res = await fetch(`${API_BASE}/api/alltag/eintrag`, {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            });
            const daten = await res.json().catch(() => null);
            if (daten) return daten;
        } catch (_) { /* gleich noch einmal */ }
        if (versuch === 0) await new Promise((fertig) => setTimeout(fertig, 2500));
    }
    return null;
}

/** Ein Feld ergänzen; liefert die Kennung der neuen Fassung oder null. */
async function alltagFeldSpeichern(kennung, feld, wert) {
    try {
        const res = await fetch(`${API_BASE}/api/alltag/eintrag/${encodeURIComponent(kennung)}`, {
            method: 'PATCH', credentials: 'same-origin', cache: 'no-store',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ [feld]: wert }),
        });
        const daten = await res.json().catch(() => null);
        return res.ok && daten && daten.eintrag ? daten.eintrag.id : null;
    } catch (_) { return null; }
}

async function _alltagHole(pfad) {
    try {
        const res = await fetch(`${API_BASE}${pfad}`, { credentials: 'same-origin', cache: 'no-store' });
        return res.ok ? await res.json() : null;
    } catch (_) { return null; }
}

// ── Morgen-Erkenntnis (2/3, Issue #254, 07.12.2026): Karte „Heute Nacht" ──
// Sätze aus GET /api/alltag/morgen; leer, wenn die letzte Nacht fehlt. Höchstens 3.
function alltagMorgenSaetze(antwort) {
    if (!antwort || antwort.vorhanden !== true || !Array.isArray(antwort.saetze)) return [];
    return antwort.saetze
        .filter((s) => typeof s === 'string' && s.trim())
        .map((s) => s.trim())
        .slice(0, 3);
}

// Einmal je Tag wegklickbar. Speicher einspielbar (Tests); jeder Zugriff abgesichert.
function alltagMorgenWeggeklickt(datum, speicher) {
    try {
        const s = speicher === undefined ? window.localStorage : speicher;
        return !!(s && datum && s.getItem('gp_alltag_morgen_weg') === datum);
    } catch (_) { return false; }
}

function alltagMorgenWegklicken(datum, speicher) {
    try {
        const s = speicher === undefined ? window.localStorage : speicher;
        if (s && datum) s.setItem('gp_alltag_morgen_weg', datum);
    } catch (_) { /* privater Modus / gesperrt: Karte verschwindet nur bis zum Neuladen */ }
}

// ── Oberfläche ──────────────────────────────────────────────────────────

(function () {
    const el = (id) => document.getElementById(id);

    // Verdrahtung null-sicher (13.11.2026): Fehlt ein Element — z. B. weil die
    // Seite aus einem alten Cache kommt und das Skript schon neuer ist —, darf
    // nicht die ganze Alltagsansicht ausfallen. Jede Zeile prueft sich selbst.
    function dran(id, ereignis, funktion) {
        const knoten = el(id);
        if (knoten) knoten.addEventListener(ereignis, funktion);
    }
    if (!el('alltag-sheet')) return;

    const zustand = { datum: _heute(), wocheBis: _heute(), essenKandidaten: [], stufen: { 5: 'sehr gut', 4: 'gut', 3: 'mittel', 2: 'schlecht', 1: 'sehr schlecht' },
        stufenListe: null, gefuehle: [], aufnahme: null, frage: null, bearbeiteId: null, offeneGrafikNacht: null,
        essenDatum: null, schaetzenLaeuft: false, ansicht: 'tag', schlafDatum: null };

    function _heute() {
        const d = new Date();
        return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
    }

    // Sprachnavigation (Issue #329): nur lesender Einstieg fuer die
    // Datumsnavigation (z. B. "Schlaf von gestern"). Eingaben werden VOR
    // jeder Zustandsaenderung strikt geprueft: nur normal|schlaf und -1|0.
    // Das Ziel-Datum wird aus dem lokalen Kalenderdatum des Handys (_heute)
    // berechnet (new Date(_heute() + 'T12:00:00') + setDate), lokal
    // formatiert (getFullYear/getMonth/getDate) — NICHT toISOString.
    // Der Einstieg selbst ruft KEIN fetch, keine Aufnahme, kein POST/PATCH/
    // DELETE, kein Speichern und keine neue Analyse auf; die bestehenden
    // lesenden Lader des gewaehlten Bereichs werden wiederverwendet.
    function alltagSprachNavigation(optionen) {
        const o = optionen || {};
        const bereich = o.bereich;
        const versatz = o.tag_offset;
        if (!['normal', 'schlaf', 'mahlzeiten'].includes(bereich)) return false;
        if (versatz !== -1 && versatz !== 0) return false;
        if (typeof versatz !== 'number' || !Number.isInteger(versatz)) return false;
        const d = new Date(_heute() + 'T12:00:00');
        d.setDate(d.getDate() + versatz);
        const ziel = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
        zustand.ansicht = 'tag';
        if (bereich === 'schlaf') zustand.schlafDatum = ziel;
        else if (bereich === 'mahlzeiten') zustand.essenDatum = ziel;
        else zustand.datum = ziel;
        unterreiterZeigen(bereich);
        oeffnen(false);
        return true;
    }
    if (typeof window !== 'undefined') window.alltagSprachNavigation = alltagSprachNavigation;

    /** Diktierten Text ins Eingabefeld legen. Gespeichert wird erst mit „Eintragen“. */
    function alltagTextVorbereiten(text) {
        const feld = el('alltag-text');
        el('alltag-text-block').hidden = false;
        feld.value = alltagAnhaengen(feld.value, text.trim());
        meldung('Noch nicht gespeichert. Sag „eintragen“ oder tippe auf Eintragen.');
        return true;
    }
    if (typeof window !== 'undefined') window.alltagTextVorbereiten = alltagTextVorbereiten;

    function meldung(text) { el('alltag-meldung').textContent = text || ''; }
    function micStatus(text) { const z = el('alltag-mic-status'); z.textContent = text || ''; z.hidden = !text; }

    function knopf(id, text, klick, klasse) {
        const b = document.createElement('button');
        b.type = 'button';
        b.id = id;
        b.className = klasse || 'alltag-knopf';
        b.textContent = text;
        b.addEventListener('click', klick);
        return b;
    }

    // ── Bericht + Mahlzeiten nachtragen (12.11.2026, Freitags-PDF) ──────────
    // Der Bericht kommt als fertiges HTML vom eigenen Server; der Schluessel
    // haengt an allen Anfragen (app.js-Fetch). Neues Fenster oder, wenn die
    // Ansicht das nicht kann, als Datei herunterladen.
    // Bericht-Vorschau (12.11.2026, Sebastians Wunsch): Der fertige Bericht
    // erscheint IM App-Fenster (iframe); „Als PDF speichern" öffnet auf dem
    // Handy den Android-Druck („In Dateien speichern"), im Browser ein Fenster.
    let berichtHtml = '';

    function berichtVorschauZeigen(html) {
        berichtHtml = html;
        const rahmen = el('bericht-vorschau-rahmen');
        rahmen.srcdoc = html;
        el('bericht-vorschau').hidden = false;
        // Aus dem Bericht zum Datensatz (15.11.2026): Der Bericht selbst bleibt
        // bewusst OHNE Skript (Projektregel — er wird auch in die pCloud/als PDF
        // abgelegt). Die Vorschau in der App hängt an die data-sprung-Stellen
        // einen Klick-Handler und springt zur passenden Stelle.
        rahmen.addEventListener('load', () => {
            try {
                const doc = rahmen.contentDocument;
                if (!doc) return;
                doc.addEventListener('click', (ev) => {
                    const ziel = ev.target && ev.target.closest ? ev.target.closest('[data-sprung]') : null;
                    if (ziel) sprungAusfuehren(ziel.getAttribute('data-sprung'));
                });
            } catch (_) { /* ohne Sprung */ }
        }, { once: true });
    }

    /** "tag:/essen:/schlaf:<JJJJ-MM-TT>" -> zur Stelle springen (strenge Prüfung). */
    function sprungAusfuehren(sprung) {
        if (typeof sprung !== 'string' || !/^(tag|essen|schlaf):\d{4}-\d{2}-\d{2}$/.test(sprung)) return;
        const teile = sprung.split(':');
        if (teile[1] > _heute()) return;
        berichtVorschauSchliessen();
        if (teile[0] === 'tag') {
            zustand.datum = teile[1];
            unterreiterZeigen('normal');
            aktualisieren();
        } else if (teile[0] === 'essen') {
            zustand.essenDatum = teile[1];
            unterreiterZeigen('mahlzeiten');
        } else {
            zustand.schlafDatum = teile[1];
            unterreiterZeigen('schlaf');
        }
        ansichtZeigen('tag');
    }

    function berichtVorschauSchliessen() {
        el('bericht-vorschau').hidden = true;
        el('bericht-vorschau-rahmen').srcdoc = '';
    }

    async function berichtInPcloud() {
        // Sebastians Wunsch (12.11.2026): Bericht direkt in die pCloud (ohne PC).
        meldung('Lade den Bericht in deine pCloud …');
        try {
            const antwort = await fetch('/api/alltag/bericht/pcloud', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ tage: zustand.berichtTage || 7 })
            });
            const daten = await antwort.json().catch(function () { return {}; });
            if (!antwort.ok) {
                meldung(daten.detail || 'pCloud hat nicht angenommen.');
                return;
            }
            meldung('✓ ' + (daten.name || 'Bericht') + ' liegt in deiner pCloud.');
        } catch (fehler) {
            meldung('pCloud gerade nicht erreichbar.');
        }
    }

    function berichtAlsPdf() {
        if (!berichtHtml) return;
        const name = alltagBerichtName(zustand.berichtTage || 7, zustand.datum).replace(/\.html$/i, '');
        const bruecke = window.HeyAgentAlltag;
        if (bruecke && typeof bruecke.berichtDrucken === 'function') {
            bruecke.berichtDrucken(berichtHtml, name);
            meldung('Druck-Fenster geöffnet — dort „In Dateien speichern" wählen (PDF).');
            return;
        }
        const adresse = URL.createObjectURL(new Blob([berichtHtml], { type: 'text/html' }));
        const fenster = window.open(adresse, '_blank');
        if (!fenster) {
            const a = document.createElement('a');
            a.href = adresse;
            a.download = name + '.html';
            document.body.appendChild(a);
            a.click();
            a.remove();
        }
        setTimeout(() => URL.revokeObjectURL(adresse), 60000);
    }

    async function berichtOeffnen(tage) {
        try {
            const res = await fetch(API_BASE + '/api/alltag/bericht?tage=' + tage, { cache: 'no-store' });
            if (!res.ok) { meldung('Bericht gerade nicht möglich (' + res.status + ').'); return; }
            zustand.berichtTage = tage;
            berichtVorschauZeigen(await res.text());
            el('alltag-bericht-tipp').hidden = false;
        } catch (_) { meldung('Bericht gerade nicht möglich.'); }
    }

    // Mahlzeiten je Tag (15.11.2026): Tagesauswahl, je Zeile Kalorien und
    // 🎙 (sprachlich anpassen), ✏️ (ändern), 🗑 (löschen). Fehlende Kalorien
    // werden beim Öffnen EINMAL automatisch geschätzt (ein Modellaufruf für
    // alle offenen) und als neue Fassung gespeichert — nur lesend gezeichnet.
    async function mahlzeitenLaden() {
        return mahlzeitenHolenUndZeichnen(true);
    }

    async function mahlzeitenHolenUndZeichnen(mitSchaetzen) {
        const liste = el('alltag-mahlzeiten-liste');
        if (!liste) return;
        if (!zustand.essenDatum) zustand.essenDatum = _heute();
        const bis = zustand.essenDatum;
        const anzeige = el('essen-datum');
        if (anzeige) {
            anzeige.textContent = bis === _heute() ? 'Heute'
                : bis.slice(8, 10) + '.' + bis.slice(5, 7) + '.';
        }
        const hinweis = el('essen-hinweis');
        if (hinweis) hinweis.hidden = false;
        const platzhalter = document.createElement('li');
        platzhalter.textContent = 'Lade …';
        liste.textContent = '';
        liste.appendChild(platzhalter);
        const daten = await _alltagHole('/api/alltag/mahlzeiten?bis=' + bis + '&tage=1');
        if (!daten || daten.ok !== true) { platzhalter.textContent = 'Nicht lesbar.'; return; }
        const ms = Array.isArray(daten.mahlzeiten) ? daten.mahlzeiten : [];
        liste.textContent = '';
        if (!ms.length) {
            platzhalter.textContent = 'An diesem Tag nichts erfasst.';
            liste.appendChild(platzhalter);
        }
        ms.forEach((m) => liste.appendChild(mahlzeitZeile(m)));
        if (mitSchaetzen) schaetzenNachholen();
    }

    function mahlzeitZeile(m) {
        const li = document.createElement('li');
        const text = document.createElement('span');
        text.className = 'essen-zeile-text';
        text.textContent = (m.zeit || '–') + ' · ' + (m.essen || '');
        li.appendChild(text);
        const kcal = document.createElement('span');
        kcal.className = 'essen-zeile-kcal';
        kcal.textContent = (m.kalorien === null || m.kalorien === undefined) ? '– kcal' : m.kalorien + ' kcal';
        li.appendChild(kcal);
        const mic = document.createElement('button');
        mic.type = 'button'; mic.className = 'alltag-knopf alltag-leise'; mic.textContent = '🎙';
        mic.title = 'Mahlzeit per Sprache anpassen';
        mic.addEventListener('click', () => mahlzeitSprache(m.kennung));
        li.appendChild(mic);
        const edit = document.createElement('button');
        edit.type = 'button'; edit.className = 'alltag-knopf alltag-leise'; edit.textContent = '✏️';
        edit.title = 'Mahlzeit ändern';
        edit.addEventListener('click', () => mahlzeitBearbeiten(li, m));
        li.appendChild(edit);
        const weg = document.createElement('button');
        weg.type = 'button'; weg.className = 'alltag-knopf alltag-leise'; weg.textContent = '🗑';
        weg.title = 'Mahlzeit löschen';
        weg.addEventListener('click', async () => {
            if (!window.confirm('Diese Mahlzeit löschen?')) return;
            try {
                await fetch(API_BASE + '/api/alltag/eintrag/' + encodeURIComponent(m.kennung),
                    { method: 'DELETE', credentials: 'same-origin', cache: 'no-store' });
            } catch (_) { }
            meldung('Mahlzeit gelöscht.');
            mahlzeitenHolenUndZeichnen(false);
        });
        li.appendChild(weg);
        return li;
    }

    /** Datum + Uhrzeit als ISO mit der Zeitzone des Geräts. */
    function _isoMitZone(datum, zeit) {
        const d = new Date(datum + 'T' + zeit + ':00');
        const pad = (n) => String(n).padStart(2, '0');
        const off = -d.getTimezoneOffset();
        const vz = off >= 0 ? '+' : '-';
        return datum + 'T' + zeit + ':00' + vz
            + pad(Math.floor(Math.abs(off) / 60)) + ':' + pad(Math.abs(off) % 60);
    }

    function mahlzeitBearbeiten(li, m) {
        li.textContent = '';
        const zeit = document.createElement('input');
        zeit.type = 'time'; zeit.step = '60'; zeit.value = m.zeit || '12:00';
        li.appendChild(zeit);
        const was = document.createElement('input');
        was.type = 'text'; was.maxLength = 200; was.value = m.essen || '';
        li.appendChild(was);
        const kcal = document.createElement('input');
        kcal.type = 'number'; kcal.min = '0'; kcal.max = '5000'; kcal.step = '10';
        kcal.className = 'essen-kcal-feld'; kcal.placeholder = 'kcal';
        kcal.value = (m.kalorien === null || m.kalorien === undefined) ? '' : String(m.kalorien);
        li.appendChild(kcal);
        const sichern = document.createElement('button');
        sichern.type = 'button'; sichern.className = 'alltag-knopf alltag-primaer'; sichern.textContent = '💾';
        sichern.title = 'Änderung speichern (neue Fassung)';
        sichern.addEventListener('click', async () => {
            const felder = {};
            if (was.value.trim()) felder.essen = was.value.trim();
            if (kcal.value !== '') {
                const wert = parseInt(kcal.value, 10);
                if (!(wert >= 0 && wert <= 5000)) { meldung('Kalorien bitte als Zahl 0–5000.'); return; }
                felder.kalorien = wert;
            }
            if (zeit.value && zeit.value !== (m.zeit || '')) {
                felder.essen_zeit = zeit.value;
            }
            if (!Object.keys(felder).length) { mahlzeitenHolenUndZeichnen(false); return; }
            try {
                const res = await fetch(API_BASE + '/api/alltag/eintrag/' + encodeURIComponent(m.kennung), {
                    method: 'PATCH', credentials: 'same-origin', cache: 'no-store',
                    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(felder),
                });
                if (!res.ok) { meldung('Nicht geändert.'); return; }
                meldung('Mahlzeit geändert.');
            } catch (_) { meldung('Nicht geändert — Verbindung?'); }
            mahlzeitenHolenUndZeichnen(false);
        });
        li.appendChild(sichern);
        const ab = document.createElement('button');
        ab.type = 'button'; ab.className = 'alltag-knopf alltag-leise'; ab.textContent = '✕';
        ab.title = 'Änderung verwerfen';
        ab.addEventListener('click', () => mahlzeitenHolenUndZeichnen(false));
        li.appendChild(ab);
    }

    /** Mahlzeit per Sprache anpassen: 🎙 → Transkript → /essen/anweisung. */
    async function mahlzeitSprache(kennung) {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            meldung('Mikrofon nur über localhost/HTTPS — bitte Tastatur nutzen.');
            return;
        }
        aufnahmeStarten(null, null, async (text) => {
            meldung('Anweisung wird umgesetzt …');
            try {
                const res = await fetch(API_BASE + '/api/alltag/essen/anweisung', {
                    method: 'POST', credentials: 'same-origin', cache: 'no-store',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ id: kennung, text: text }),
                });
                const daten = await res.json().catch(() => null);
                if (!daten || daten.ok !== true) {
                    meldung('Nicht geändert: ' + ((daten && (daten.grund || daten.detail)) || 'unbekannt'));
                    return;
                }
                meldung(daten.geloescht ? 'Mahlzeit gelöscht.' : 'Mahlzeit angepasst.');
            } catch (_) { meldung('Nicht geändert — Verbindung?'); }
            mahlzeitenHolenUndZeichnen(false);
        });
    }

    /** Automatik: fehlende Kalorien einmal schätzen lassen (ein Modellaufruf). */
    async function schaetzenNachholen() {
        if (zustand.schaetzenLaeuft) return;
        zustand.schaetzenLaeuft = true;
        try {
            const res = await fetch(API_BASE + '/api/alltag/essen/schaetzen?tage=14', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' }, body: '{}',
            });
            const daten = await res.json().catch(() => null);
            if (daten && daten.ok === true && daten.geschaetzt > 0) {
                mahlzeitenHolenUndZeichnen(false);
            }
        } catch (_) { /* still — die Anzeige steht schon */ }
        zustand.schaetzenLaeuft = false;
    }

    function essenTagWechseln(schritt) {
        if (!zustand.essenDatum) zustand.essenDatum = _heute();
        const d = new Date(zustand.essenDatum + 'T12:00:00');
        d.setDate(d.getDate() + schritt);
        const neu = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
        if (neu > _heute()) return;
        zustand.essenDatum = neu;
        mahlzeitenHolenUndZeichnen(false);
    }

    // Auswertung (12.11.2026, Sebastians Wunsch): je Tag die Mahlzeiten, doppelte
    // zusammengefuehrt (gleicher Text innerhalb 60 Minuten), Wiederholungen.
    async function auswertungLaden() {
        const status = el('essen-auswertung-status');
        const wieder = el('essen-wiederholungen');
        const tageListe = el('essen-tage');
        if (!status || !wieder || !tageListe) return;
        wieder.textContent = '';
        tageListe.textContent = '';
        const daten = await _alltagHole('/api/alltag/essen/auswertung?tage=14');
        if (!daten || daten.ok !== true) { status.textContent = 'Auswertung nicht lesbar.'; return; }
        const tage = Array.isArray(daten.tage) ? daten.tage : [];
        const wiederholungen = Array.isArray(daten.wiederholungen) ? daten.wiederholungen : [];
        const mitInhalt = tage.filter((t) => t.anzahl > 0);
        status.textContent = 'Letzte 14 Tage: ' + (daten.summe || 0) + ' Mahlzeiten'
            + (mitInhalt.length ? ' an ' + mitInhalt.length + ' Tagen.' : '.');
        if (wiederholungen.length) {
            wiederholungen.forEach((w) => {
                const li = document.createElement('li');
                const namen = Array.isArray(w.tage) ? w.tage.map((d) => String(d).slice(8, 10) + '.') : [];
                li.textContent = '🔁 ' + w.text + ' — ' + w.anzahl + '×'
                    + (namen.length ? ' (' + namen.join(' ') + ')' : '');
                wieder.appendChild(li);
            });
        } else {
            const li = document.createElement('li');
            li.textContent = 'Noch keine Wiederholungen — dafür braucht es einen Eintrag mindestens zweimal.';
            wieder.appendChild(li);
        }
        if (!mitInhalt.length) {
            const li = document.createElement('li');
            li.textContent = 'Keine Mahlzeiten in den letzten 14 Tagen.';
            tageListe.appendChild(li);
            return;
        }
        mitInhalt.forEach((t) => {
            const li = document.createElement('li');
            const zeilen = (Array.isArray(t.mahlzeiten) ? t.mahlzeiten : [])
                .map((m) => (m.zeit || '–') + ' ' + m.text).join(' · ');
            li.textContent = tagDeutsch(t.datum) + ' — ' + t.anzahl + (t.anzahl === 1 ? ' Mahlzeit: ' : ' Mahlzeiten: ') + zeilen;
            tageListe.appendChild(li);
        });
    }

    function tagDeutsch(iso) {
        try {
            const d = new Date(String(iso) + 'T12:00:00');
            return d.toLocaleDateString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit' });
        } catch (_) { return String(iso || ''); }
    }

    // Kalorienschätzer (13.11.2026, Sebastians Wunsch): EIN Modellaufruf für die
    // Mahlzeiten der letzten 14 Tage. Die Antwort ist ausdruecklich eine Schätzung.
    async function kalorienSchaetzen() {
        const status = el('essen-kalorien-status');
        const liste = el('essen-kalorien-tage');
        if (!status || !liste) return;
        liste.textContent = '';
        status.textContent = 'Kalorien werden geschätzt … (ein Modellaufruf)';
        try {
            const res = await fetch(API_BASE + '/api/alltag/essen/kalorien?tage=14', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' }, body: '{}',
            });
            const daten = await res.json().catch(() => null);
            if (!daten || daten.ok !== true) {
                status.textContent = 'Nicht geschätzt: ' + ((daten && (daten.grund || daten.detail)) || 'unbekannt');
                return;
            }
            const tage = Array.isArray(daten.tage) ? daten.tage : [];
            status.textContent = 'Zusammen ' + (daten.summe_kcal || 0) + ' kcal — ' + (daten.hinweis || '');
            tage.forEach((t) => {
                const li = document.createElement('li');
                const werte = (Array.isArray(t.posten) ? t.posten : [])
                    .map((x) => (x.kcal === null || x.kcal === undefined ? '?' : x.kcal)).join(' + ');
                li.textContent = tagDeutsch(t.datum) + ' — ' + (t.gesamt_kcal || 0) + ' kcal (' + werte + ')'
                    + (t.ohne_schaetzung ? ' · ' + t.ohne_schaetzung + ' ohne Schätzung' : '');
                liste.appendChild(li);
            });
        } catch (_) { status.textContent = 'Nicht geschätzt — Verbindung?'; }
    }


    async function mahlzeitEintragen() {
        const status = el('alltag-mahlzeit-status');
        const zeit = el('alltag-mahlzeit-zeit').value;
        const was = el('alltag-mahlzeit-was').value.trim();
        status.hidden = false;
        if (!zeit || !was) { status.textContent = 'Bitte Zeit und Was angeben.'; return; }
        status.textContent = 'Wird eingetragen …';
        try {
            const res = await fetch(API_BASE + '/api/alltag/mahlzeit', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ zeit: zeit, was: was, datum: zustand.essenDatum || _heute() }),
            });
            const daten = await res.json().catch(() => null);
            if (!daten || daten.ok !== true) {
                status.textContent = 'Nicht eingetragen: ' + ((daten && (daten.grund || daten.detail)) || 'unbekannt');
                return;
            }
            el('alltag-mahlzeit-was').value = '';
            status.textContent = 'Eingetragen: ' + zeit + ' · ' + was;
            mahlzeitenLaden();
        } catch (_) { status.textContent = 'Nicht eingetragen — Verbindung?'; }
    }

    // Alte Eintraege nach Mahlzeiten durchsuchen; das Modell prueft jeden
    // Eintrag (maskiert). Uebernommen wird nur auf Tipp als neue Fassung.
    async function essenVorschlagen() {
        const status = el('alltag-essen-status');
        status.hidden = false;
        status.textContent = 'Suche Mahlzeiten in alten Einträgen …';
        el('alltag-essen-uebernehmen').hidden = true;
        try {
            const res = await fetch(API_BASE + '/api/alltag/essen-nachlauf', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: '{}', cache: 'no-store',
            });
            const daten = await res.json();
            if (!daten.ok) { status.textContent = 'Nachtragen nicht möglich: ' + (daten.fehler || 'unbekannt'); return; }
            zustand.essenKandidaten = Array.isArray(daten.kandidaten) ? daten.kandidaten : [];
            if (!zustand.essenKandidaten.length) {
                status.textContent = 'Keine neuen Mahlzeiten gefunden (' + daten.geprueft + ' Einträge geprüft' +
                    (daten.mehr_offen ? ', ' + daten.mehr_offen + ' noch offen' : '') + ').';
                return;
            }
            const b = zustand.essenKandidaten[0];
            status.textContent = zustand.essenKandidaten.length + ' Vorschläge (z. B. „' + b.essen +
                '“ vom ' + b.datum + ')' + (daten.mehr_offen ? ' — ' + daten.mehr_offen + ' Einträge noch offen' : '') +
                '. Übernehmen legt neue Fassungen an; nichts wird überschrieben.';
            el('alltag-essen-uebernehmen').hidden = false;
        } catch (_) { status.textContent = 'Nachtragen gerade nicht möglich.'; }
    }

    async function essenUebernehmen() {
        const status = el('alltag-essen-status');
        const kandidaten = Array.isArray(zustand.essenKandidaten) ? zustand.essenKandidaten : [];
        if (!kandidaten.length) return;
        status.textContent = 'Übernehme …';
        try {
            const res = await fetch(API_BASE + '/api/alltag/essen-nachlauf', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ schreiben: true, kandidaten: kandidaten }),
                cache: 'no-store',
            });
            const daten = await res.json();
            status.textContent = daten.ok
                ? (daten.geschrieben + ' Einträge ergänzt (neue Fassungen).')
                : ('Nicht übernommen: ' + (daten.fehler || 'unbekannt'));
            zustand.essenKandidaten = [];
            el('alltag-essen-uebernehmen').hidden = true;
            aktualisieren();
        } catch (_) { status.textContent = 'Übernehmen gerade nicht möglich.'; }
    }

    dran('alltag-bericht-3', 'click', () => berichtOeffnen(3));
    dran('alltag-bericht-7', 'click', () => berichtOeffnen(7));
    dran('bericht-vorschau-zu', 'click', berichtVorschauSchliessen);
    dran('bericht-vorschau-schliessen', 'click', berichtVorschauSchliessen);
    dran('bericht-vorschau-pdf', 'click', berichtAlsPdf);
    dran('bericht-vorschau-pcloud', 'click', berichtInPcloud);

    dran('bericht-vorschau-korrigieren', 'click', function () {
        // Vom Bericht direkt zum Ändern (12.11./15.11.2026): Vorschau schließen,
        // Normal-Reiter in der Tagesansicht zeigen — dort hängt an jedem Eintrag
        // „Ändern"/„Löschen"; es wird eine neue Fassung gespeichert (append-only).
        berichtVorschauSchliessen();
        unterreiterZeigen('normal');
        ansichtZeigen('tag');
        if (window.toast) window.toast('Jeden Eintrag mit „Ändern" anpassen — die Berichte lesen dieselben Daten.');
    });
    dran('alltag-mahlzeit-speichern', 'click', mahlzeitEintragen);
    dran('essen-kalorien-knopf', 'click', kalorienSchaetzen);
    dran('alltag-essen-knopf', 'click', essenVorschlagen);
    dran('alltag-essen-uebernehmen', 'click', essenUebernehmen);

    // Blatt
    function oeffnen(mitAufnahme) {
        // Direkter Einstieg (z. B. Erinnerung): Bereich in app.js anmelden, sie führt den Verlaufseintrag
        if (el('alltag-sheet').hidden) window.appAktiviereTab?.('alltag', { ohneInit: true });
        el('alltag-sheet').hidden = false;
        ansichtZeigen(zustand.ansicht || 'tag');
        vorgabenLaden();
        aktualisieren();
        morgenLaden();
        if (mitAufnahme) aufnahmeStarten();
    }

    function schliessen() {
        aufnahmeAbbrechen();
        zustand.zeitfenster = null;
        el('alltag-sheet').hidden = true;
    }

    async function vorgabenLaden() {
        if (zustand.stufenListe) return;
        const v = await _alltagHole('/api/alltag/vorgaben');
        if (!v || !v.ok) return;
        zustand.stufenListe = v.stimmung;
        zustand.gefuehle = v.grundgefuehle || [];
        zustand.stufen = {};
        for (const s of v.stimmung) zustand.stufen[s.wert] = s.wort;
    }

    async function aktualisieren() {
        const offen = await _alltagHole('/api/alltag/offen');
        el('alltag-offen').textContent = alltagOffenText(offen);
        if (offen && offen.ok && window.HeyAgentAlltag && typeof window.HeyAgentAlltag.standSetzen === 'function') {
            try { window.HeyAgentAlltag.standSetzen(JSON.stringify(offen)); } catch (_) { /* App ohne S7 */ }
        }
        tagZeichnen(await _alltagHole('/api/alltag/tag?datum=' + zustand.datum));
        wocheZeichnen(await _alltagHole('/api/alltag/woche?bis=' + zustand.wocheBis));
    }

    // Nur beim Öffnen des Reiters, nicht in aktualisieren(): /morgen fragt bei
    // verbundenem stats.fm die Musik-API ab — nicht nach jedem Speichern.
    async function morgenLaden() {
        morgenZeichnen(await _alltagHole('/api/alltag/morgen'));
    }

    // Karte „Heute Nacht" (Issue #254): nur mit Sätzen und nicht weggeklickt.
    function morgenZeichnen(antwort) {
        const karte = el('alltag-morgen-karte');
        const liste = el('alltag-morgen-saetze');
        if (!karte || !liste) return;
        const saetze = alltagMorgenSaetze(antwort);
        const datum = antwort && typeof antwort.datum === 'string' ? antwort.datum : '';
        if (!saetze.length || alltagMorgenWeggeklickt(datum)) {
            karte.hidden = true;
            return;
        }
        liste.replaceChildren(...saetze.map((satz) => {
            const li = document.createElement('li');
            li.textContent = satz;
            return li;
        }));
        karte.dataset.datum = datum;
        karte.hidden = false;
    }
    dran('alltag-morgen-weg', 'click', () => {
        const karte = el('alltag-morgen-karte');
        if (!karte) return;
        alltagMorgenWegklicken(karte.dataset.datum || '');
        karte.hidden = true;
    });

    // Wochenübersicht: sieben Tage bis zum gewählten Tag, Antippen springt zum Tag
    function alltagAnspannungProzent(anspannung) {
        if (anspannung === null || anspannung === undefined || Number.isNaN(Number(anspannung))) return 0;
        const n = Math.max(0, Math.min(100, Number(anspannung)));
        return n === 0 ? 4 : Math.round(n);
    }

    function alltagSchlafProzent(schlafMin) {
        if (!schlafMin || schlafMin <= 0) return 0;
        return Math.max(6, Math.min(100, Math.round((Number(schlafMin) / 540) * 100)));
    }

    function _miniBalken(prozent, wertText, extraKlasse) {
        const zelle = document.createElement('span');
        zelle.className = 'alltag-woche-zelle';
        const spur = document.createElement('span');
        spur.className = 'alltag-balken';
        const fuellung = document.createElement('span');
        fuellung.className = 'alltag-balken-fuellung' + (extraKlasse ? ' ' + extraKlasse : '');
        fuellung.style.width = prozent + '%';
        spur.appendChild(fuellung);
        const zahl = document.createElement('span');
        zahl.className = 'alltag-woche-zahl';
        zahl.textContent = wertText;
        zelle.append(spur, zahl);
        return zelle;
    }

    function _kpiKarte(label, wert, zusatz) {
        const k = document.createElement('div');
        k.className = 'alltag-kpi-karte';
        const l = document.createElement('span');
        l.className = 'alltag-kpi-label';
        l.textContent = label;
        const w = document.createElement('strong');
        w.className = 'alltag-kpi-wert';
        w.textContent = wert;
        k.append(l, w);
        if (zusatz) {
            const z = document.createElement('span');
            z.className = 'alltag-kpi-zusatz';
            z.textContent = zusatz;
            k.appendChild(z);
        }
        return k;
    }

    function wocheZeichnen(woche) {
        const kpi = el('alltag-woche-kpi');
        const liste = el('alltag-woche-liste');
        liste.replaceChildren();
        if (kpi) kpi.replaceChildren();
        const tage = woche && woche.ok && Array.isArray(woche.tage) ? woche.tage : [];
        if (kpi && tage.length) {
            const s = (woche && woche.schnitt) || {};
            const summeEintraege = tage.reduce((acc, t) => acc + (Number(t.eintraege) || 0), 0);
            const aktiveTage = tage.filter((t) => (Number(t.eintraege) || 0) > 0 || t.schlaf_min).length;
            kpi.append(
                _kpiKarte('Ø Stimmung', s.stimmung !== null && s.stimmung !== undefined ? alltagKomma(s.stimmung) + ' / 5' : '—', ''),
                _kpiKarte('Ø Anspannung', s.anspannung !== null && s.anspannung !== undefined ? String(Math.round(s.anspannung)) + ' / 100' : '—', ''),
                _kpiKarte('Ø Schlaf', s.schlaf_min ? alltagSchlafKurz(s.schlaf_min) : '—', 'pro Nacht'),
                _kpiKarte('Erfasste Tage', aktiveTage + ' / ' + tage.length, summeEintraege + (summeEintraege === 1 ? ' Eintrag' : ' Einträge'))
            );
        }
        for (const t of tage) {
            const li = document.createElement('li');
            const b = document.createElement('button');
            b.type = 'button';
            b.id = 'alltag-woche-tag-' + t.datum;
            b.className = 'alltag-woche-zeile' + (t.datum === zustand.datum ? ' alltag-woche-aktiv' : '');
            const name = document.createElement('span');
            name.className = 'alltag-woche-name';
            name.textContent = alltagWochenTagText(t);

            const stimmungZelle = _miniBalken(
                alltagStimmungProzent(t.stimmung),
                t.stimmung !== null && t.stimmung !== undefined ? alltagKomma(t.stimmung) : '—',
                ''
            );
            const anspannungZelle = _miniBalken(
                alltagAnspannungProzent(t.anspannung),
                t.anspannung !== null && t.anspannung !== undefined ? String(Math.round(t.anspannung)) : '—',
                'alltag-balken-anspannung'
            );
            const schlafZelle = _miniBalken(
                alltagSchlafProzent(t.schlaf_min),
                t.schlaf_min ? alltagSchlafKurz(t.schlaf_min) : '—',
                'alltag-balken-schlaf'
            );
            const eintraegeZahl = document.createElement('span');
            eintraegeZahl.className = 'alltag-woche-anzahl';
            const nE = Number(t.eintraege) || 0;
            const nM = Number(t.mahlzeiten) || 0;
            eintraegeZahl.textContent = nM ? (nE + ' (' + nM + '🍽)') : String(nE);

            const werte = document.createElement('span');
            werte.className = 'alltag-woche-werte';
            werte.textContent = alltagWochenWerte(t);
            b.append(name, stimmungZelle, anspannungZelle, schlafZelle, eintraegeZahl, werte);
            // Tag antippen öffnet direkt die Tagesansicht (Woche-Anker zustand.wocheBis bleibt erhalten).
            b.addEventListener('click', () => {
                zustand.datum = t.datum;
                ansichtZeigen('tag');
                aktualisieren();
            });
            li.appendChild(b);
            liste.appendChild(li);
        }
        el('alltag-woche-schnitt').textContent = woche && woche.ok ? alltagWochenSchnittText(woche.schnitt) : '';
        const erkenntnisse = el('alltag-woche-erkenntnisse');
        erkenntnisse.replaceChildren();
        const zeilen = woche && woche.ok && Array.isArray(woche.erkenntnisse) ? woche.erkenntnisse : [];
        for (const z of alltagErkenntnisFolge(zeilen)) {
            const teile = alltagErkenntnisTeile(z);
            const li = document.createElement('li');
            li.className = 'alltag-erkenntnis';
            const symbol = document.createElement('span');
            symbol.className = 'alltag-erkenntnis-symbol';
            symbol.setAttribute('aria-hidden', 'true');
            symbol.textContent = teile.symbol;
            const text = document.createElement('span');
            text.className = 'alltag-erkenntnis-text';
            if (teile.titel) {
                const titel = document.createElement('strong');
                titel.className = 'alltag-erkenntnis-titel';
                titel.textContent = teile.titel;
                text.append(titel, document.createElement('br'));
            }
            text.append(teile.rest);
            li.append(symbol, text);
            erkenntnisse.appendChild(li);
        }
        if (tage.length && !zeilen.length) {
            const li = document.createElement('li');
            li.className = 'alltag-leise-text';
            li.textContent = 'Zusammenhänge erscheinen ab 4 Tagen mit Stimmung und Uhr-Nacht.';
            erkenntnisse.appendChild(li);
        }
        el('alltag-woche').hidden = !tage.length || (zustand.ansicht || 'tag') !== 'woche';
    }

    /** Formular zur Direkt-Bearbeitung der Tätigkeit eines Eintrags. */
    function alltagInlineEditor(e, onSpeichern, onAbbrechen) {
        const span = document.createElement('span');
        span.className = 'alltag-edit-zeile';

        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'alltag-feld alltag-edit-feld';
        input.value = (e && (e.aktivitaet || e.originalworte)) || '';
        input.placeholder = 'Tätigkeit eingeben…';

        const mic = knopf('alltag-edit-mic-' + (e ? e.id : 'neu'), '🎙', () => {
            if (typeof aufnahmeStarten === 'function') aufnahmeStarten(input, mic);
        }, 'alltag-knopf alltag-feld-mic');
        mic.setAttribute('aria-label', 'Diktat anhängen');

        const speichern = () => {
            if (typeof onSpeichern === 'function') onSpeichern(input.value.trim());
        };

        const abbrechen = () => {
            if (typeof onAbbrechen === 'function') onAbbrechen();
        };

        input.addEventListener('keydown', (evt) => {
            if (evt.key === 'Enter') { evt.preventDefault(); speichern(); }
            if (evt.key === 'Escape') { evt.preventDefault(); abbrechen(); }
        });

        const btnSave = knopf('alltag-edit-save-' + (e ? e.id : 'neu'), '💾 Speichern', speichern, 'alltag-knopf alltag-primaer');
        const btnCancel = knopf('alltag-edit-cancel-' + (e ? e.id : 'neu'), '✖', abbrechen, 'alltag-knopf alltag-leise');

        span.append(input, mic, btnSave, btnCancel);
        setTimeout(() => { try { input.focus(); } catch (_) {} }, 10);
        return span;
    }

    // Tagesablauf
    function tagZeichnen(tag) {
        const liste = el('alltag-tag-liste');
        liste.replaceChildren();
        el('alltag-datum').textContent = zustand.datum === _heute() ? 'Heute'
            : zustand.datum.slice(8, 10) + '.' + zustand.datum.slice(5, 7) + '.';
        const eintraege = tag && tag.ok ? tag.eintraege : [];
        const bloecke = tag && tag.ok && Array.isArray(tag.schlaf) ? tag.schlaf : [];
        const naechte = tag && tag.ok ? tag.naechte_uhr : [];
        const inWachphase = new Set();
        const blockZeilen = new Map();
        const eintragZeilen = new Map();

        if (bloecke.length) {
            // Der Vergleich gilt der Nacht zum Tag; bei einer geteilten Nacht (zwei Blöcke) nur einmal,
            // unter dem letzten Block – den nimmt auch das Backend (_naechte_je_tag).
            const letzteNacht = bloecke.filter((x) => !x.nickerchen).pop();
            for (const b of bloecke) {
                const gruppe = document.createDocumentFragment();
                blockZeilen.set(b, gruppe);
                const bKey =b.key || ((b.nacht_zum || 'tag') + '_' + (b.einschlafen || '00:00').replace(':', '') + '_' + (b.aufwachen || '00:00').replace(':', ''));
                const li = document.createElement('li');
                li.className = 'alltag-zeile alltag-zeile-uhr';

                const textSpan = document.createElement('span');
                textSpan.className = 'alltag-zeile-text';
                textSpan.textContent = alltagBlockText(b);
                const vergleich = b === letzteNacht && tag && tag.nacht_vergleich ? alltagNachtVergleichText(tag.nacht_vergleich) : '';
                if (vergleich) {
                    const v = document.createElement('span');
                    v.className = 'alltag-nacht-vergleich';
                    v.id = 'alltag-nacht-vergleich-' + bKey;
                    v.textContent = vergleich;
                    textSpan.append(document.createElement('br'), v);
                }
                li.appendChild(textSpan);

                const leiste = document.createElement('span');
                leiste.className = 'alltag-zeile-leiste';

                const istOffen = (zustand.offeneGrafikNacht === bKey);
                const btnGrafik = knopf('alltag-grafik-btn-' + bKey, istOffen ? '▲ Verbergen' : '📊 Grafik', () => {
                    zustand.offeneGrafikNacht = (zustand.offeneGrafikNacht === bKey ? null : bKey);
                    tagZeichnen(tag);
                }, 'alltag-knopf alltag-leise');
                btnGrafik.title = istOffen ? 'Schlaf-Grafik verbergen' : 'Schlaf-Grafik anzeigen';
                btnGrafik.setAttribute('aria-expanded', String(istOffen));
                leiste.appendChild(btnGrafik);
                li.appendChild(leiste);

                if (istOffen) {
                    li.appendChild(alltagSchlafGrafik(b));
                }

                gruppe.appendChild(li);

                const wphasen = Array.isArray(b.wachphasen) ? b.wachphasen : [];
                for (const wp of wphasen) {
                    const wpLi = document.createElement('li');
                    wpLi.className = 'alltag-zeile alltag-zeile-wachphase';

                    const wpText = document.createElement('span');
                    wpText.className = 'alltag-zeile-text';
                    wpText.textContent = alltagWachphaseText(wp);
                    wpLi.appendChild(wpText);

                    // Prüfe, ob bereits ein passender Eintrag in dieser Wachphase liegt
                    const passend = eintraege.find((e) => {
                        if (e.art !== 'stunde') return false;
                        const v = e.von;
                        const bi = e.bis;
                        return v && bi && v >= wp.von && bi <= wp.bis;
                    });

                    const leiste = document.createElement('span');
                    leiste.className = 'alltag-zeile-leiste';

                    if (passend) {
                        inWachphase.add(passend.id);
                        if (zustand.bearbeiteId === passend.id) {
                            wpLi.appendChild(alltagInlineEditor(passend, async (neuText) => {
                                zustand.bearbeiteId = null;
                                await alltagFeldSpeichern(passend.id, 'aktivitaet', neuText);
                                aktualisieren();
                            }, () => {
                                zustand.bearbeiteId = null;
                                tagZeichnen(tag);
                            }));
                        } else {
                            const eText = document.createElement('span');
                            eText.className = 'alltag-wachphase-eintrag-text';
                            eText.textContent = ' · ' + alltagEintragText(passend, zustand.stufen);
                            wpLi.appendChild(eText);

                            const felder = passend.fehlt && passend.fehlt.length ? alltagRueckfragen(passend.fehlt) : ALLTAG_FELDER;
                            const bEdit = knopf('alltag-edit-' + passend.id, '✏️', () => {
                                zustand.bearbeiteId = passend.id;
                                tagZeichnen(tag);
                            }, 'alltag-knopf alltag-leise');
                            bEdit.title = 'Tätigkeit bearbeiten';
                            bEdit.setAttribute('aria-label', 'Tätigkeit bearbeiten');
                            leiste.appendChild(bEdit);

                            leiste.appendChild(knopf('alltag-ergaenzen-' + passend.id, alltagWachphaseKnopfText(true),
                                () => rueckfrageStarten(passend.id, felder)));
                            wpLi.appendChild(leiste);
                        }
                    } else {
                        leiste.appendChild(knopf('alltag-wachphase-btn-' + (wp.von_uhr || 'wp'), alltagWachphaseKnopfText(false), () => {
                            wachphaseErfassen(wp);
                        }));
                        wpLi.appendChild(leiste);
                    }
                    gruppe.appendChild(wpLi);
                }
            }
        } else {
            for (const n of naechte || []) {
                const li = document.createElement('li');
                li.className = 'alltag-zeile alltag-zeile-uhr';
                li.textContent = alltagNachtText(n);
                liste.appendChild(li);
            }
        }

        for (const e of eintraege) {
            if (inWachphase.has(e.id)) continue;
            const li = document.createElement('li');
            li.className = 'alltag-zeile' + (e.fehlt && e.fehlt.length ? ' alltag-zeile-luecke' : '');
            if (zustand.bearbeiteId === e.id) {
                li.appendChild(alltagInlineEditor(e, async (neuText) => {
                    zustand.bearbeiteId = null;
                    await alltagFeldSpeichern(e.id, 'aktivitaet', neuText);
                    aktualisieren();
                }, () => {
                    zustand.bearbeiteId = null;
                    tagZeichnen(tag);
                }));
            } else {
                if (e.art === 'stunde') {
                    const karte = document.createElement('div');
                    karte.className = 'alltag-zeile-karte';
                    const kopf = document.createElement('div');
                    kopf.className = 'alltag-karte-kopf';
                    const zeitSpan = (String(e.von || '').slice(11, 16) || '??:??')
                        + '–' + (String(e.bis || '').slice(11, 16) || '??:??');
                    const zeitBadge = document.createElement('span');
                    zeitBadge.className = 'alltag-zeit-badge';
                    zeitBadge.textContent = zeitSpan;
                    kopf.appendChild(zeitBadge);

                    if (e.stimmung !== null && e.stimmung !== undefined) {
                        const sPill = document.createElement('span');
                        sPill.className = 'alltag-wert-pill';
                        const wort = zustand.stufen && zustand.stufen[e.stimmung];
                        sPill.textContent = '😊 ' + (wort || e.stimmung);
                        kopf.appendChild(sPill);
                    }
                    if (e.anspannung !== null && e.anspannung !== undefined) {
                        const aPill = document.createElement('span');
                        aPill.className = 'alltag-wert-pill';
                        aPill.textContent = '⚡ ' + e.anspannung;
                        kopf.appendChild(aPill);
                    }
                    karte.appendChild(kopf);

                    const body = document.createElement('div');
                    body.className = 'alltag-karte-body';
                    body.textContent = e.aktivitaet || e.originalworte || alltagEintragText(e, zustand.stufen);
                    karte.appendChild(body);

                    if (e.essen) {
                        const essenRow = document.createElement('div');
                        essenRow.className = 'alltag-karte-essen';
                        essenRow.textContent = '🍽 ' + e.essen;
                        karte.appendChild(essenRow);
                    }
                    if (Array.isArray(e.gefuehle) && e.gefuehle.length) {
                        const gf = document.createElement('div');
                        gf.className = 'alltag-gefuehle-reihe';
                        e.gefuehle.forEach((g) => {
                            const chip = document.createElement('span');
                            chip.className = 'alltag-gefuehl-chip';
                            chip.textContent = String(g);
                            gf.appendChild(chip);
                        });
                        karte.appendChild(gf);
                    }
                    li.appendChild(karte);
                } else {
                    const text = document.createElement('span');
                    text.className = 'alltag-zeile-text';
                    text.textContent = alltagEintragText(e, zustand.stufen);
                    li.appendChild(text);
                }
                const leiste = document.createElement('span');
                leiste.className = 'alltag-zeile-leiste';
                if (e.art === 'stunde') {
                    const felder = e.fehlt && e.fehlt.length ? alltagRueckfragen(e.fehlt) : ALLTAG_FELDER;
                    const bEdit = knopf('alltag-edit-' + e.id, '✏️', () => {
                        zustand.bearbeiteId = e.id;
                        tagZeichnen(tag);
                    }, 'alltag-knopf alltag-leise');
                    bEdit.title = 'Tätigkeit bearbeiten';
                    bEdit.setAttribute('aria-label', 'Tätigkeit bearbeiten');
                    leiste.appendChild(bEdit);

                    leiste.appendChild(knopf('alltag-ergaenzen-' + e.id, e.fehlt && e.fehlt.length ? 'Ergänzen' : 'Ändern',
                        () => rueckfrageStarten(e.id, felder)));
                }
                leiste.appendChild(knopf('alltag-loeschen-' + e.id, 'Löschen', () => loeschen(e.id), 'alltag-knopf alltag-leise'));
                li.appendChild(leiste);
            }
            eintragZeilen.set(e, li);
        }
        for (const teil of alltagTagesfolge(bloecke, eintraege.filter((e) => !inWachphase.has(e.id)))) {
            liste.appendChild(teil.block ? blockZeilen.get(teil.block) : eintragZeilen.get(teil.eintrag));
        }
        el('alltag-tag-leer').hidden = eintraege.length + bloecke.length + (naechte ? naechte.length : 0) > 0;
    }

    async function loeschen(kennung) {
        if (!window.confirm('Diesen Eintrag löschen?')) return;
        try {
            await fetch(`${API_BASE}/api/alltag/eintrag/${encodeURIComponent(kennung)}`,
                { method: 'DELETE', credentials: 'same-origin', cache: 'no-store' });
        } catch (_) { meldung('Löschen ging nicht.'); }
        aktualisieren();
    }

    function tagWechseln(schritt) {
        const d = new Date(zustand.datum + 'T12:00:00');
        d.setDate(d.getDate() + schritt);
        const neu = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
        if (neu > _heute()) return;
        zustand.datum = neu;
        zustand.wocheBis = neu;
        aktualisieren();
    }

    // Rückfragen: ein Feld nach dem anderen, überspringbar
    function rueckfrageStarten(kennung, felder) {
        zustand.frage = { kennung: kennung, felder: felder.slice() };
        naechsteFrage();
    }

    function rueckfrageEnde() {
        if (zustand.frage) meldung('Alles gespeichert.');
        zustand.frage = null;
        el('alltag-rueckfrage').hidden = true;
        el('alltag-antworten').replaceChildren();
        aktualisieren();
    }

    async function antworten(feld, wert) {
        const neu = await alltagFeldSpeichern(zustand.frage.kennung, feld, wert);
        if (!neu) { meldung('Nicht gespeichert — bitte noch einmal.'); return; }
        zustand.frage.kennung = neu;
        naechsteFrage();
    }

    function naechsteFrage() {
        const z = zustand.aufnahme && zustand.aufnahme.ziel;
        if (z && el('alltag-antworten').contains(z)) aufnahmeAbbrechen();   // Feld verschwindet gleich
        const f = zustand.frage;
        if (!f || !f.felder.length) { rueckfrageEnde(); return; }
        const feld = f.felder.shift();
        el('alltag-rueckfrage').hidden = false;
        el('alltag-frage').textContent = ALLTAG_FRAGEN[feld];
        const box = el('alltag-antworten');
        box.replaceChildren();
        if (feld === 'stimmung') {
            const stufen = zustand.stufenListe || Object.keys(zustand.stufen).sort().reverse()
                .map((w) => ({ wert: Number(w), wort: zustand.stufen[w] }));
            for (const s of stufen) {
                box.appendChild(knopf('alltag-stimmung-' + s.wert, s.wort, () => antworten('stimmung', s.wert), 'alltag-knopf alltag-wahl'));
            }
        } else if (feld === 'anspannung') {
            const regler = document.createElement('input');
            regler.type = 'range'; regler.min = '0'; regler.max = '100'; regler.step = '5'; regler.value = '30';
            regler.id = 'alltag-anspannung-regler';
            regler.className = 'alltag-regler';
            const wert = document.createElement('output');
            wert.id = 'alltag-anspannung-wert';
            wert.textContent = regler.value;
            regler.addEventListener('input', () => { wert.textContent = regler.value; });
            box.append(regler, wert,
                knopf('alltag-anspannung-ok', 'OK', () => antworten('anspannung', Number(regler.value)), 'alltag-knopf alltag-primaer'));
        } else if (feld === 'gefuehle') {
            const gewaehlt = [];
            zustand.gefuehle.forEach((g, i) => {
                const b = knopf('alltag-gefuehl-' + i, g, () => {
                    const pos = gewaehlt.indexOf(g);
                    if (pos === -1) gewaehlt.push(g); else gewaehlt.splice(pos, 1);
                    b.setAttribute('aria-pressed', String(pos === -1));
                }, 'alltag-knopf alltag-wahl');
                b.setAttribute('aria-pressed', 'false');
                box.appendChild(b);
            });
            box.append(knopf('alltag-gefuehle-ok', 'OK', () => {
                const liste = alltagGefuehle(gewaehlt, zustand.gefuehle);
                if (liste.length) antworten('gefuehle', liste); else naechsteFrage();
            }, 'alltag-knopf alltag-primaer'));
        } else {
            const text = document.createElement('input');
            text.type = 'text'; text.id = 'alltag-aktivitaet-feld'; text.className = 'alltag-feld';
            text.placeholder = 'z. B. Wäsche gemacht';
            const mic = knopf('alltag-aktivitaet-mic', '🎙', () => aufnahmeStarten(text, mic), 'alltag-knopf alltag-feld-mic');
            mic.setAttribute('aria-label', 'Tätigkeit diktieren');
            box.append(text, mic, knopf('alltag-aktivitaet-ok', 'OK', () => {
                const wert = text.value.trim();
                if (wert) antworten('aktivitaet', wert); else naechsteFrage();
            }, 'alltag-knopf alltag-primaer'));
        }
    }

    function wachphaseErfassen(wp) {
        zustand.zeitfenster = { von: wp.von, bis: wp.bis };
        el('alltag-text-block').hidden = false;
        el('alltag-text').focus();
        meldung('Wachphase ' + (wp.von_uhr || '') + '–' + (wp.bis_uhr || '') + ': Was hast du da gemacht?');
    }

    // Eintragen
    async function eintragen(text, quelle) {
        if (!text || !text.trim()) return;
        meldung('Wird eingetragen …');
        const zf = zustand.zeitfenster;
        zustand.zeitfenster = null;
        const antwort = await alltagSenden(text.trim(), quelle, zf && zf.von, zf && zf.bis, _nachtragFuer());
        if (!antwort) {
            // Nicht angekommen (Backend startet noch / kurz weg): den Text ins
            // Feld zurücklegen — ein Tipp genügt, nichts ist verloren (12.11.).
            const feld = el('alltag-text');
            if (feld && !feld.value.trim()) {
                feld.value = text.trim();
                el('alltag-text-block').hidden = false;
            }
            meldung('Nicht angekommen — dein Text steht im Textfeld, noch einmal senden.');
            return;
        }
        if (antwort && Array.isArray(antwort.eintraege) && antwort.eintraege.length === 2) {
            meldung('Zwei Einträge eingetragen — vor und nach dem Nickerchen.');
        } else {
            meldung(alltagAntwortText(antwort));
        }
        if (antwort && antwort.eintrag) {
            const fragen = alltagRueckfragen(antwort.fehlt);
            if (fragen.length) { rueckfrageStarten(antwort.eintrag.id, fragen); return; }
        }
        aktualisieren();
    }

    // Aufnahme (AudioWorklet wie app.js; WAV über dessen encodeWav). Ohne ``ziel`` wird der Text
    // ein Eintrag; mit ``ziel`` (Textfeld) wird er dort angehängt. Immer nur eine Aufnahme.
    /** Meldet der Android-App, ob gerade aufgenommen wird (15.11.2026): solange
     *  laeuft, verschiebt die App den Mi-Fitness-Abgleich — erst aufnehmen, der
     *  Abgleich kommt spaeter. Null-sicher: ohne Bruecke passiert nichts. */
    function meldeBeschaeftigt(an) {
        try {
            const bruecke = window.HeyAgentAlltag;
            if (bruecke && typeof bruecke.beschaeftigt === 'function') bruecke.beschaeftigt(!!an);
        } catch (_) { /* App ohne diese Bruecke */ }
    }

    function aufnahmeFreigeben() {
        meldeBeschaeftigt(false);
        const a = zustand.aufnahme;
        if (!a) return;
        alltagMikrofonSchliessen(a);
        zustand.aufnahme = null;
        el('alltag-aufnahme').textContent = '🎙 Sprechen';
        el('alltag-aufnahme').classList.remove('alltag-hoert');
        if (a.knopf) { a.knopf.textContent = '🎙'; a.knopf.classList.remove('alltag-hoert'); }
    }

    function aufnahmeAbbrechen() { aufnahmeFreigeben(); micStatus(''); }

    async function aufnahmeStarten(ziel, feldKnopf, zweck) {
        if (zustand.oeffnet) return;   // Mikrofon öffnet noch (Freigabe-Dialog) — Doppeltipp ignorieren
        if (zustand.aufnahme) { aufnahmeStoppen(); return; }
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            micStatus('Mikrofon nur über localhost/HTTPS — bitte „Tastatur" nehmen.');
            return;
        }
        let offen;
        zustand.oeffnet = true;
        try {
            offen = await alltagMikrofonOeffnen(navigator.mediaDevices,
                window.AudioContext || window.webkitAudioContext, window.AudioWorkletNode);
        } catch (err) {
            micStatus('Mikrofon nicht verfügbar — bitte „Tastatur" nehmen.');
            return;
        } finally {
            zustand.oeffnet = false;
        }
        if (el('alltag-sheet').hidden || (ziel && !ziel.isConnected)) {   // inzwischen geschlossen
            alltagMikrofonSchliessen(offen);
            return;
        }
        zustand.aufnahme = Object.assign(offen, { ziel: ziel || null, knopf: feldKnopf || null,
            zweck: zweck || null });
        meldeBeschaeftigt(true);
        if (feldKnopf) {
            feldKnopf.textContent = '■';
            feldKnopf.classList.add('alltag-hoert');
            micStatus('Ich höre zu — noch einmal 🎙 tippen, wenn du fertig bist.');
        } else {
            el('alltag-aufnahme').textContent = '■ Fertig';
            el('alltag-aufnahme').classList.add('alltag-hoert');
            micStatus('Ich höre zu — erzähl von der letzten Stunde.');
        }
    }

    async function aufnahmeStoppen() {
        const a = zustand.aufnahme;
        if (!a) return;
        const rate = a.ctx.sampleRate || 48000;
        const stuecke = a.stuecke;
        const ziel = a.ziel;
        aufnahmeFreigeben();
        if (!stuecke.length) {
            micStatus('');
            meldung('Aufnahme war leer — bitte noch einmal sprechen.');
            return;
        }
        micStatus('Wird verschriftet …');
        let text = '';
        try {
            const form = new FormData();
            form.append('file', encodeWav(stuecke, rate), 'audio.wav');
            const res = await fetch(`${API_BASE}/api/sprache/transkript`, { method: 'POST', credentials: 'same-origin', body: form });
            const daten = await res.json().catch(() => ({}));
            text = typeof daten.text === 'string' ? daten.text.trim() : '';
        } catch (_) { /* unten gemeldet */ }
        micStatus('');
        if (!text) { meldung('Nichts verstanden — noch einmal oder „Tastatur".'); return; }
        if (a.zweck) {
            // Eigener Zweck (15.11.2026): z. B. Mahlzeit per Sprache anpassen —
            // der Text geht an den Aufrufer statt in den Alltags-Eintrag.
            try { el('alltag-aufnahme').textContent = '🎙 Sprechen'; el('alltag-aufnahme').classList.remove('alltag-hoert'); } catch (_) { }
            try { a.zweck(text); } catch (_) { }
            return;
        }
        if (ziel) {
            if (!ziel.isConnected) return;   // Feld ist inzwischen weg
            ziel.value = alltagAnhaengen(ziel.value, text);
            ziel.focus();
            return;
        }
        eintragen(text, 'sprache');
    }

    function tastatur() {
        aufnahmeAbbrechen();
        el('alltag-text-block').hidden = false;
        el('alltag-text').focus();
    }

    // Verdrahtung
    // Öffnen läuft über die Modul-Tab-Leiste (app.js); der Kopfzeilen-Knopf
    // #alltag-btn entfiel am 08.11.2026 (war doppelt zur Tab-Leiste).
    if (typeof window !== 'undefined') window.alltagOeffnen = () => oeffnen(false);
    // ── Unterreiter im Alltag (15.11.2026, Sebastians Wunsch) ─────────────
    // Normal (Tag + Woche), Mahlzeiten (frueher eigener Reiter), Schlaf.
    // Ein Unterreiter je Durchgang; Mahlzeiten und Schlaf laden erst beim
    // Oeffnen — der Tagesablauf bleibt der schnelle Weg beim App-Start.
    /** Nachtrag-Daten fuer den Sende-Weg (15.11.2026): nur ausserhalb von Heute.
     *  Nur das Datum — die Uhrzeit und den Anschluss bestimmt der Server
     *  (aktuelle Uhrzeit, Anschluss an den Zieldatum-Tag). Keine Zeile, kein
     *  Zeitfeld mehr in der Oberflaeche (Sebastians Befund vom Abend). */
    function _nachtragFuer() {
        try {
            if (!zustand.datum || zustand.datum === _heute()) return null;
            return { datum: zustand.datum };
        } catch (_) { return null; }
    }

    // ── Übergeordneter Tag/Woche-Umschalter (15.11.2026, Sebastians Vorgabe:
    // EIN Umschalter für alle Reiter). Tag: Tagesablauf/Mahlzeiten des Tages/
    // Nacht des Tages. Woche: Wochenansicht/Auswertung/Nächte-Liste.
    function sichtbar(id) { const e = el(id); return !!e && !e.hidden; }

    function ansichtZeigen(a) {
        zustand.ansicht = (a === 'woche') ? 'woche' : 'tag';
        const an = zustand.ansicht === 'tag';
        const tagBtn = el('alltag-ansicht-tag');
        const wocheBtn = el('alltag-ansicht-woche');
        if (tagBtn) { tagBtn.classList.toggle('alltag-ansicht-aktiv', an); tagBtn.setAttribute('aria-selected', an ? 'true' : 'false'); }
        if (wocheBtn) { wocheBtn.classList.toggle('alltag-ansicht-aktiv', !an); wocheBtn.setAttribute('aria-selected', an ? 'false' : 'true'); }
        const teile = [
            ['alltag-tag', an], ['alltag-woche', !an],
            ['essen-mahlzeiten', an], ['essen-auswertung', !an],
            ['alltag-schlaf-tag', an], ['alltag-schlaf-woche', !an],
        ];
        teile.forEach(([id, zeige]) => { const e = el(id); if (e) e.hidden = !zeige; });
        // Nachladen des gerade sichtbaren Bereichs
        if (sichtbar('alltag-panel-schlaf')) {
            if (an) { try { schlafTagZeichnen(); } catch (_) { } }
            else { try { schlafLaden(); } catch (_) { } }
        }
    }

    // Schlaf tagesweise (15.11.2026): die Nacht des Tages, aufgedröselt mit
    // Grafik — dieselben Blöcke wie im Tagesablauf, eine Quelle.
    function _lokalIsoAusInput(wert) {
        const s = String(wert || '').trim();
        if (s.length < 16 || s.indexOf('T') !== 10) return '';
        return _isoMitZone(s.slice(0, 10), s.slice(11, 16));
    }

    function _schlafQuelleLabel(quelle) {
        if (quelle === 'manuell') return 'Manuell (ohne Phasen)';
        if (quelle === 'korrigiert') return 'Bearbeitet';
        if (quelle === 'gemischt') return 'Uhr + Manuell';
        return 'Uhr';
    }

    function _schlafManuellVorbelegen(datum) {
        const von = el('schlaf-manuell-von');
        const bis = el('schlaf-manuell-bis');
        if (!von || !bis || !datum) return;
        const d = new Date(datum + 'T12:00:00');
        d.setDate(d.getDate() - 1);
        const vortag = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-'
            + String(d.getDate()).padStart(2, '0');
        von.value = vortag + 'T23:00';
        bis.value = datum + 'T07:00';
    }

    async function _schlafAnsichtenAktualisieren() {
        await schlafTagZeichnen();
        try { await tagZeichnen(); } catch (_) {}
        try { await wocheZeichnen(); } catch (_) {}
        try { await schlafLaden(); } catch (_) {}
    }

    async function schlafManuellSpeichern(ev) {
        if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
        const von = el('schlaf-manuell-von');
        const bis = el('schlaf-manuell-bis');
        const st = el('schlaf-manuell-status');
        if (!von || !bis) return;
        const beginn = _lokalIsoAusInput(von.value);
        const ende = _lokalIsoAusInput(bis.value);
        if (!beginn || !ende) {
            if (st) st.textContent = 'Bitte Einschlaf- und Aufwachzeit angeben.';
            return;
        }
        if (st) st.textContent = 'Speichere …';
        try {
            const res = await fetch(API_BASE + '/api/alltag/schlaf/manuell', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ beginn: beginn, ende: ende }),
            });
            const daten = await res.json().catch(() => ({}));
            if (!res.ok || !daten.ok) {
                if (st) st.textContent = daten.detail || daten.fehler || 'Nicht gespeichert.';
                return;
            }
            const zielTag = String(bis.value).slice(0, 10);
            if (/^\d{4}-\d{2}-\d{2}$/.test(zielTag) && zielTag <= _heute()) {
                zustand.schlafDatum = zielTag;
            }
            await _schlafAnsichtenAktualisieren();
            if (st) st.textContent = '✓ Manuell gespeichert.';
        } catch (_) {
            if (st) st.textContent = 'Speichern fehlgeschlagen — Verbindung?';
        }
    }

    function _schlafBearbeitenOeffnen(karte, basis, kennung, status) {
        const alt = karte.querySelector('.alltag-schlaf-bearbeiten');
        if (alt) { alt.remove(); return; }
        const form = document.createElement('div');
        form.className = 'alltag-schlaf-bearbeiten';
        const basisDatum = basis.nacht_zum || zustand.schlafDatum || _heute();
        const dVor = new Date(basisDatum + 'T12:00:00');
        dVor.setDate(dVor.getDate() - 1);
        const startUhr = basis.einschlafen || basis.von_uhr || basis.von || '23:00';
        const endeUhr = basis.aufwachen || basis.bis_uhr || basis.bis || '07:00';
        const einTag = startUhr >= endeUhr
            ? (dVor.getFullYear() + '-' + String(dVor.getMonth() + 1).padStart(2, '0') + '-'
                + String(dVor.getDate()).padStart(2, '0'))
            : basisDatum;

        const vonLbl = document.createElement('label');
        vonLbl.textContent = 'Eingeschlafen';
        const vonIn = document.createElement('input');
        vonIn.type = 'datetime-local';
        const rohVon = basis.beginn_iso || basis.von_iso;
        vonIn.value = rohVon ? String(rohVon).slice(0, 16) : (einTag + 'T' + startUhr);
        vonLbl.appendChild(vonIn);

        const bisLbl = document.createElement('label');
        bisLbl.textContent = 'Aufgewacht';
        const bisIn = document.createElement('input');
        bisIn.type = 'datetime-local';
        const rohBis = basis.ende_iso || basis.bis_iso;
        bisIn.value = rohBis ? String(rohBis).slice(0, 16) : (basisDatum + 'T' + endeUhr);
        bisLbl.appendChild(bisIn);

        const knopfZeile = document.createElement('div');
        knopfZeile.className = 'alltag-schlaf-aktionen';
        const sichern = document.createElement('button');
        sichern.type = 'button';
        sichern.className = 'alltag-knopf alltag-primaer';
        sichern.textContent = '💾 Änderungen speichern';
        sichern.addEventListener('click', async () => {
            const neuBeginn = _lokalIsoAusInput(vonIn.value);
            const neuEnde = _lokalIsoAusInput(bisIn.value);
            if (!neuBeginn || !neuEnde) { status.textContent = 'Bitte beide Zeiten angeben.'; return; }
            try {
                const res = await fetch(API_BASE + '/api/alltag/schlaf/' + encodeURIComponent(kennung), {
                    method: 'PATCH', credentials: 'same-origin', cache: 'no-store',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ beginn: neuBeginn, ende: neuEnde }),
                });
                const daten = await res.json().catch(() => ({}));
                if (!res.ok || !daten.ok) {
                    status.textContent = daten.detail || daten.fehler || 'Änderung fehlgeschlagen.';
                    return;
                }
                await _schlafAnsichtenAktualisieren();
                status.textContent = '✓ Schlafzeit aktualisiert.';
            } catch (_) {
                status.textContent = 'Ändern fehlgeschlagen — Verbindung?';
            }
        });
        const abbruch = document.createElement('button');
        abbruch.type = 'button';
        abbruch.className = 'alltag-knopf alltag-leise';
        abbruch.textContent = 'Abbrechen';
        abbruch.addEventListener('click', () => form.remove());
        knopfZeile.appendChild(sichern);
        knopfZeile.appendChild(abbruch);

        form.appendChild(vonLbl);
        form.appendChild(bisLbl);
        form.appendChild(knopfZeile);
        karte.appendChild(form);
    }

    async function schlafTagZeichnen() {
        const status = el('alltag-schlaf-tag-status');
        const inhalt = el('alltag-schlaf-tag-inhalt');
        if (!status || !inhalt) return;
        if (!zustand.schlafDatum) zustand.schlafDatum = _heute();
        const datum = zustand.schlafDatum;
        _schlafManuellVorbelegen(datum);
        const anzeige = el('schlaf-datum');
        if (anzeige) {
            anzeige.textContent = datum === _heute() ? 'Heute'
                : datum.slice(8, 10) + '.' + datum.slice(5, 7) + '.';
        }
        status.textContent = 'Lade …';
        inhalt.textContent = '';
        const tag = await _alltagHole('/api/alltag/tag?datum=' + datum);
        if (!tag || tag.ok !== true) { status.textContent = 'Nicht lesbar.'; return; }
        const bloecke = Array.isArray(tag.schlaf) ? tag.schlaf : [];
        if (!bloecke.length) { status.textContent = 'Für diesen Tag keine Schlafdaten.'; return; }
        status.textContent = '';
        bloecke.forEach((b) => {
            const karte = document.createElement('div');
            karte.className = 'alltag-schlaf-karte';
            const kopf = document.createElement('h4');
            kopf.textContent = alltagBlockText(b);
            const quelle = document.createElement('span');
            quelle.className = 'alltag-schlaf-quelle';
            quelle.textContent = _schlafQuelleLabel(b.quelle);
            kopf.appendChild(quelle);
            karte.appendChild(kopf);
            karte.appendChild(alltagSchlafGrafik(b));
            const phasen = Array.isArray(b.phasen) ? b.phasen : [];
            if (phasen.length) {
                const ul = document.createElement('ul');
                ul.className = 'alltag-schlaf-phasen';
                phasen.forEach((ph) => {
                    const li = document.createElement('li');
                    li.textContent = String(ph.beginn || '').slice(11, 16) + '–'
                        + String(ph.ende || '').slice(11, 16) + ' · ' + (ph.stufe || 'unbekannt');
                    ul.appendChild(li);
                });
                karte.appendChild(ul);
            }
            const kennungen = Array.isArray(b.ids) && b.ids.length ? b.ids : (b.id ? [b.id] : []);
            const abschnitte = Array.isArray(b.abschnitte) ? b.abschnitte : [];
            if (kennungen.length) {
                const aktionen = document.createElement('div');
                aktionen.className = 'alltag-schlaf-aktionen';
                if (kennungen.length === 1) {
                    const bearb = document.createElement('button');
                    bearb.type = 'button';
                    bearb.className = 'alltag-knopf alltag-leise';
                    bearb.textContent = '✏️ Bearbeiten';
                    bearb.addEventListener('click', () => _schlafBearbeitenOeffnen(karte, b, kennungen[0], status));
                    aktionen.appendChild(bearb);
                } else {
                    abschnitte.forEach((abschn) => {
                        if (!abschn || !abschn.id) return;
                        const bearbA = document.createElement('button');
                        bearbA.type = 'button';
                        bearbA.className = 'alltag-knopf alltag-leise';
                        bearbA.textContent = '✏️ ' + (abschn.von_uhr || abschn.von || '') + '–' + (abschn.bis_uhr || abschn.bis || '');
                        bearbA.addEventListener('click', () => _schlafBearbeitenOeffnen(
                            karte,
                            { nacht_zum: b.nacht_zum, ...abschn },
                            abschn.id,
                            status
                        ));
                        aktionen.appendChild(bearbA);
                    });
                }

                const loesch = document.createElement('button');
                loesch.type = 'button';
                loesch.className = 'alltag-knopf alltag-leise';
                loesch.textContent = '🗑 Löschen';
                loesch.addEventListener('click', async () => {
                    try {
                        for (const kid of kennungen) {
                            const res = await fetch(API_BASE + '/api/alltag/schlaf/' + encodeURIComponent(kid), {
                                method: 'DELETE', credentials: 'same-origin', cache: 'no-store',
                            });
                            if (!res.ok) {
                                status.textContent = 'Löschen fehlgeschlagen.';
                                return;
                            }
                        }
                        await _schlafAnsichtenAktualisieren();
                        status.textContent = '✓ Schlafeintrag gelöscht.';
                    } catch (_) {
                        status.textContent = 'Löschen fehlgeschlagen — Verbindung?';
                    }
                });
                aktionen.appendChild(loesch);
                karte.appendChild(aktionen);
            }
            inhalt.appendChild(karte);
        });
    }

    function schlafTagWechseln(schritt) {
        if (!zustand.schlafDatum) zustand.schlafDatum = _heute();
        const d = new Date(zustand.schlafDatum + 'T12:00:00');
        d.setDate(d.getDate() + schritt);
        const neu2 = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
        if (neu2 > _heute()) return;
        zustand.schlafDatum = neu2;
        schlafTagZeichnen();
    }

    const UNTERREITER = ['normal', 'mahlzeiten', 'schlaf'];

    function unterreiterZeigen(name) {
        if (!UNTERREITER.includes(name)) name = 'normal';
        UNTERREITER.forEach((u) => {
            const panel = el('alltag-panel-' + u);
            if (panel) panel.hidden = u !== name;
            const knopf = el('alltag-ur-' + u);
            if (knopf) {
                knopf.classList.toggle('alltag-ur-aktiv', u === name);
                knopf.setAttribute('aria-selected', u === name ? 'true' : 'false');
            }
        });
        if (name === 'mahlzeiten') { try { mahlzeitenLaden(); auswertungLaden(); } catch (_) {} }
        if (name === 'schlaf') {
            if ((zustand.ansicht || 'tag') === 'woche') { try { schlafLaden(); } catch (_) {} }
            else { try { schlafTagZeichnen(); } catch (_) {} }
        }
        // Der Tag/Woche-Umschalter gilt für alle Reiter: Teile passend zeigen.
        ansichtZeigen(zustand.ansicht || 'tag');
    }

    // Schlaf-Uebersicht (15.11.2026, Sebastians Wunsch): dieselben Zeilen wie
    // im Bericht — die Route liefert sie fertig formatiert ("text"), nur lesend.
    async function schlafLaden() {
        const status = el('alltag-schlaf-status');
        const schnitt = el('alltag-schlaf-schnitt');
        const balkenBox = el('alltag-schlaf-woche-balken');
        const liste = el('alltag-schlaf-liste');
        if (!status || !liste) return;
        status.textContent = 'Schlaf wird geladen …';
        liste.textContent = '';
        if (balkenBox) balkenBox.textContent = '';
        if (schnitt) schnitt.textContent = '';
        const daten = await _alltagHole('/api/alltag/schlaf');
        if (!daten || daten.ok !== true) { status.textContent = 'Schlaf gerade nicht lesbar.'; return; }
        const zeilen = String(daten.text || '').split('\n').map((z) => z.trim()).filter(Boolean);
        const naechteZeilen = zeilen.filter((z) => !z.startsWith('Schnitt '));
        if (!naechteZeilen.length) { status.textContent = 'Noch keine Schlafdaten.'; return; }
        const schnittZeile = zeilen.find((z) => z.startsWith('Schnitt '));
        if (schnitt && schnittZeile) schnitt.textContent = schnittZeile;
        if (balkenBox && Array.isArray(daten.bloecke)) {
            const nurNaechte = daten.bloecke.filter((b) => !b.nickerchen).slice(-14).reverse();
            nurNaechte.forEach((b) => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'alltag-schlaf-woche-eintrag';
                const datumTxt = document.createElement('span');
                datumTxt.className = 'alltag-schlaf-woche-tag';
                const d = String(b.nacht_zum || '');
                datumTxt.textContent = d.length === 10 ? (d.slice(8, 10) + '.' + d.slice(5, 7) + '.') : d;
                const spur = document.createElement('span');
                spur.className = 'alltag-balken';
                const fill = document.createElement('span');
                fill.className = 'alltag-balken-fuellung alltag-balken-schlaf';
                fill.style.width = alltagSchlafProzent(b.schlaf_min) + '%';
                spur.appendChild(fill);
                const dauer = document.createElement('span');
                dauer.className = 'alltag-schlaf-woche-wert';
                dauer.textContent = alltagSchlafKurz(b.schlaf_min)
                    + (b.einschlafen && b.aufwachen ? (' · ' + b.einschlafen + '–' + b.aufwachen) : '');
                btn.append(datumTxt, spur, dauer);
                btn.addEventListener('click', () => {
                    if (b.nacht_zum) zustand.schlafDatum = b.nacht_zum;
                    ansichtZeigen('tag');
                    schlafTagZeichnen();
                });
                balkenBox.appendChild(btn);
            });
        }
        status.textContent = 'Letzte Nächte — neueste zuerst (gleiche Zahlen wie im Bericht).';
        naechteZeilen.slice().reverse().forEach((zeile) => {
            const li = document.createElement('li');
            li.textContent = zeile;
            liste.appendChild(li);
        });
    }

    dran('alltag-ur-normal', 'click', () => unterreiterZeigen('normal'));
    dran('alltag-ur-mahlzeiten', 'click', () => unterreiterZeigen('mahlzeiten'));
    dran('alltag-ur-schlaf', 'click', () => unterreiterZeigen('schlaf'));

    // Fuer andere Stellen (Tab-Verdrahtung, Chat): Mahlzeiten im Alltag zeigen.
    if (typeof window !== 'undefined') window.essenOeffnen = () => { try { oeffnen(false); unterreiterZeigen('mahlzeiten'); } catch (_) {} };
    if (typeof window !== 'undefined') window.alltagUnterreiter = (name) => { try { oeffnen(false); unterreiterZeigen(name); } catch (_) {} };
    dran('alltag-close', 'click', schliessen);
    dran('alltag-sheet', 'click', (ev) => { if (ev.target === el('alltag-sheet')) schliessen(); });
    dran('alltag-aufnahme', 'click', () => aufnahmeStarten());
    dran('alltag-text-mic', 'click', () => aufnahmeStarten(el('alltag-text'), el('alltag-text-mic')));
    dran('alltag-tastatur', 'click', tastatur);
    dran('alltag-senden', 'click', () => {
        const feld = el('alltag-text');
        const text = feld.value;
        feld.value = '';
        eintragen(text, 'tastatur');
    });
    dran('alltag-ueberspringen', 'click', naechsteFrage);
    dran('alltag-tag-vor', 'click', () => tagWechseln(-1));
    dran('alltag-tag-weiter', 'click', () => tagWechseln(1));
    dran('essen-tag-vor', 'click', () => essenTagWechseln(-1));
    dran('essen-tag-weiter', 'click', () => essenTagWechseln(1));
    dran('alltag-ansicht-tag', 'click', () => ansichtZeigen('tag'));
    dran('alltag-ansicht-woche', 'click', () => ansichtZeigen('woche'));
    dran('schlaf-tag-vor', 'click', () => schlafTagWechseln(-1));
    dran('schlaf-tag-weiter', 'click', () => schlafTagWechseln(1));
    dran('alltag-schlaf-manuell', 'submit', schlafManuellSpeichern);


    if (alltagAufnahmeGewuenscht(window.location.search)) oeffnen(true);
})();
