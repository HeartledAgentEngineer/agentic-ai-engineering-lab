// Sonos Music Drop Vollausbau (21.11.2026): Gruppen, Stereopaare, Balance, Transport & Stimmfilter.
// Aufgezeichnet wird nichts: nur Pegel- und Stimmband-Kennzahlen (0..1) gehen ans eigene Backend.
// Reines DOM (textContent/replaceChildren), keine externen URLs.
//
// Test:  node tests/test_sonos.js sonos.js   (aus dem frontend-Ordner)

/** RMS eines Audioblocks, auf 0..1 gebracht (abwärtskompatibel für Tests). */
function sonosPegelAusWerten(werte) {
    if (!werte || !werte.length) return 0;
    let summe = 0;
    for (let i = 0; i < werte.length; i++) summe += werte[i] * werte[i];
    const rms = Math.sqrt(summe / werte.length);
    return Math.min(1, rms * 2.5);
}

/**
 * Stimmband-Analyse (wie SonosMusicDrop analyze_voice_block): Bass-/Klick-Schutz.
 * Seit 24.11.2026 zusätzlich Ton-Schutz (Scheitelfaktor im Sprachband < 1,75) und
 * Rausch-Schutz (Periodizität im Grundton-Bereich 70..400 Hz < 0,35). Gleich wie
 * sonos_drop.sprach_block_analysieren. rate = Abtastrate, ohne Angabe 44,1 kHz.
 */
function sonosStimmeAnalysieren(werte, rate) {
    if (!werte || !werte.length) {
        return { pegel: 0, ist_sprache: false, zcr: 0, crest: 0, periodizitaet: 0 };
    }
    let hi = werte[0];
    let lo = werte[0];
    for (let i = 1; i < werte.length; i++) {
        if (werte[i] > hi) hi = werte[i];
        if (werte[i] < lo) lo = werte[i];
    }
    const rawPeak = Math.max(Math.abs(hi), Math.abs(lo));
    if (rawPeak < 1e-4) {
        return { pegel: 0, ist_sprache: false, zcr: 0, crest: 0, periodizitaet: 0 };
    }
    if (hi === lo || werte.length < 16) {
        return { pegel: Math.min(1, rawPeak), ist_sprache: true, zcr: 0, crest: 1, periodizitaet: 1 };
    }

    const abtast = rate > 0 ? rate : 44100;
    // Gleiche Grenzfrequenz unabhängig von der Abtastrate (0,022 war auf 44,1 kHz abgestimmt).
    const alpha = Math.min(1, (0.022 * 44100) / abtast);
    let lpBass = werte[0];
    let prevHp = 0;
    let sumSq = 0;
    let voicePeak = 0;
    let zeroCrossings = 0;
    let prevVal = 0;
    const n = werte.length;
    const band = new Array(n);

    for (let i = 0; i < n; i++) {
        const x = werte[i];
        lpBass += alpha * (x - lpBass);
        const hp = x - lpBass;
        const bp = 0.5 * (hp + prevHp);
        prevHp = hp;
        band[i] = bp;
        const ab = Math.abs(bp);
        if (ab > voicePeak) voicePeak = ab;
        sumSq += bp * bp;
        if ((bp >= 0 && prevVal < 0) || (bp < 0 && prevVal >= 0)) zeroCrossings++;
        prevVal = bp;
    }

    const voiceRms = Math.sqrt(sumSq / n);
    const zcr = zeroCrossings / n;
    const crest = rawPeak / Math.max(voiceRms, 1e-6);
    const bandRatio = voiceRms / Math.max(rawPeak, 1e-6);
    let istSprache = zcr >= 0.008 && zcr <= 0.42 && crest <= 7.0 && bandRatio >= 0.14;
    let periodizitaet = 0;
    if (istSprache) {
        // Ton-Schutz: reiner Ton ~1,41, Stimme mit Obertönen >= 2,0.
        const ton = voicePeak / Math.max(voiceRms, 1e-9) < 1.75;
        // Periodizität: auf ~11 kHz herunterrechnen, Autokorrelation für 70..400 Hz Grundton.
        const d = Math.max(1, Math.round(abtast / 11025));
        const y = [];
        for (let i = 0; i + d <= n; i += d) {
            let s = 0;
            for (let j = 0; j < d; j++) s += band[i + j];
            y.push(s / d);
        }
        const r = abtast / d;
        const m = y.length;
        const lagMin = Math.max(2, Math.floor(r / 400));
        const lagMax = Math.min(Math.floor(m / 2), Math.floor(r / 70) + 1);
        for (let lag = lagMin; lag <= lagMax; lag++) {
            let zaehler = 0, ea = 0, eb = 0;
            for (let i = 0; i + lag < m; i++) {
                zaehler += y[i] * y[i + lag];
                ea += y[i] * y[i];
                eb += y[i + lag] * y[i + lag];
            }
            const nenner = Math.sqrt(ea * eb);
            if (nenner > 0 && zaehler / nenner > periodizitaet) periodizitaet = zaehler / nenner;
        }
        periodizitaet = Math.min(1, periodizitaet);
        istSprache = !ton && periodizitaet >= 0.35;
    }
    const voiceLevel = Math.min(1, Math.min(voicePeak, voiceRms * 2.4));
    const pegel = istSprache ? voiceLevel : voiceLevel * 0.35;
    return {
        pegel: Math.max(0, Math.min(1, pegel)),
        ist_sprache: istSprache,
        zcr: zcr,
        crest: crest,
        periodizitaet: periodizitaet,
    };
}

/** Beschriftung des großen Schalters. */
function sonosKnopfText(an) {
    return an ? '⏹ Zuhören beenden' : '🎙 Zuhören einschalten';
}

/** Kurzer Status aus GET /api/sonos/stand. */
function sonosStatusText(stand) {
    if (!stand || !stand.ok) return 'Sonos-Status gerade nicht lesbar.';
    if (!Array.isArray(stand.boxen) || !stand.boxen.length) {
        return 'Noch keine Boxen verbunden — automatische Suche läuft oder „Boxen suchen“ tippen.';
    }
    if (!stand.an) return 'Aus — das Handy hört nicht mit.';
    if (Array.isArray(stand.pausiert_durch_uns) && stand.pausiert_durch_uns.length) {
        return 'Hört mit — Musik pausiert (Stille setzt sie fort).';
    }
    if (stand.geduckt) return 'Hört mit — die Musik ist gerade runtergedreht (Stille holt sie zurück).';
    if (stand.sensor_weg) return 'Hört mit — aber der Pegel kommt gerade nicht an. Bildschirm anlassen!';
    return 'Hört mit.';
}

/** Geräte-Zeile: welche Gruppen sieht die App gerade? */
function sonosGeraeteText(stand) {
    if (!stand || !stand.ok) return '';
    const gruppen = Array.isArray(stand.gruppen) ? stand.gruppen : [];
    if (!gruppen.length) return stand.fehler || 'Keine Gruppen gefunden.';
    return gruppen.map((g) => {
        const name = g.label || g.name || 'Gruppe';
        return (g.lautstaerke === null || g.lautstaerke === undefined) ? name : name + ' — ' + g.lautstaerke + ' %';
    }).join(' · ');
}

/** Aktuell laufender Titel aus den Gruppen. */
function sonosTrackText(stand) {
    if (!stand || !stand.ok || !Array.isArray(stand.gruppen)) return '';
    for (let i = 0; i < stand.gruppen.length; i++) {
        const g = stand.gruppen[i];
        if (g.current_track && (g.transport === 'PLAYING' || g.transport === 'TRANSITIONING')) {
            return '♪ ' + g.current_track;
        }
    }
    for (let i = 0; i < stand.gruppen.length; i++) {
        if (stand.gruppen[i].current_track) return '♪ ' + stand.gruppen[i].current_track;
    }
    return '';
}

(function () {
    if (typeof document === 'undefined') return;
    const el = (id) => document.getElementById(id);
    if (!el('sonos-sheet')) return;

    const TAKT_MS = 120;
    const STAND_MS = 2500;
    const zustand = {
        an: false, strom: null, kontext: null, analyser: null,
        puffer: null, takt: null, taktStand: null, schieberAktiv: false,
    };

    function meldung(text) { el('sonos-status').textContent = text || ''; }

    function pegelZeigen(wert) {
        el('sonos-pegel-balken').style.width = Math.round(wert * 100) + '%';
        el('sonos-pegel-wert').textContent = wert.toFixed(2).replace('.', ',');
    }

    function knopf(text, title, onClick) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'alltag-knopf sonos-knopf-klein';
        b.textContent = text;
        if (title) b.title = title;
        b.addEventListener('click', onClick);
        return b;
    }

    async function postJson(pfad, koerper) {
        const res = await fetch(API_BASE + pfad, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(koerper),
            cache: 'no-store',
        });
        return res.json();
    }

    function paarKarteBauen(paar) {
        const box = document.createElement('div');
        box.className = 'sonos-paar-karte';
        const mitglieder = Array.isArray(paar.mitglieder) ? paar.mitglieder : [];
        const titel = document.createElement('div');
        const seitenInfo = mitglieder.map((m) => {
            const seite = m.side || '?';
            const mik = m.mic === true ? ' (Mikro)' : (m.mic === false ? ' (ohne Mikro)' : '');
            return seite + ': ' + (m.name || m.ip) + mik;
        }).join(' · ');
        titel.textContent = 'Stereopaar: ' + seitenInfo;
        box.appendChild(titel);

        const erster = mitglieder[0] || {};
        const masterWert = (erster.master !== null && erster.master !== undefined) ? erster.master : 25;
        const zeileMaster = document.createElement('div');
        zeileMaster.className = 'sonos-slider-zeile';
        const mLabel = document.createElement('span');
        mLabel.textContent = 'Paar-Lautstärke:';
        const mWert = document.createElement('span');
        mWert.textContent = masterWert + ' %';
        const mSlider = document.createElement('input');
        mSlider.type = 'range';
        mSlider.min = '0';
        mSlider.max = '100';
        mSlider.value = String(masterWert);
        mSlider.addEventListener('pointerdown', () => { zustand.schieberAktiv = true; });
        mSlider.addEventListener('input', () => { mWert.textContent = mSlider.value + ' %'; });
        mSlider.addEventListener('change', async () => {
            zustand.schieberAktiv = false;
            try { await postJson('/api/sonos/paar/lautstaerke', { pair_key: paar.key, wert: Number(mSlider.value) }); }
            catch (_) { meldung('Paar-Lautstärke nicht setzbar.'); }
        });
        zeileMaster.appendChild(mLabel);
        zeileMaster.appendChild(mSlider);
        zeileMaster.appendChild(mWert);
        box.appendChild(zeileMaster);

        const lMit = mitglieder.find((m) => m.side === 'L') || mitglieder[0] || {};
        const rMit = mitglieder.find((m) => m.side === 'R') || mitglieder[1] || {};
        const lVol = (lMit.volume !== null && lMit.volume !== undefined) ? Number(lMit.volume) : 100;
        const rVol = (rMit.volume !== null && rMit.volume !== undefined) ? Number(rMit.volume) : 100;
        const zeileBal = document.createElement('div');
        zeileBal.className = 'sonos-slider-zeile';
        const bLabel = document.createElement('span');
        bLabel.textContent = 'Balance L/R:';
        const bWert = document.createElement('span');
        bWert.textContent = lVol + '/' + rVol;
        const bSlider = document.createElement('input');
        bSlider.type = 'range';
        bSlider.min = '-100';
        bSlider.max = '100';
        bSlider.value = String(rVol - lVol);
        bSlider.addEventListener('pointerdown', () => { zustand.schieberAktiv = true; });
        bSlider.addEventListener('input', () => {
            const v = Number(bSlider.value);
            const links = v <= 0 ? 100 : Math.max(0, 100 - v);
            const rechts = v >= 0 ? 100 : Math.max(0, 100 + v);
            bWert.textContent = links + '/' + rechts;
        });
        bSlider.addEventListener('change', async () => {
            zustand.schieberAktiv = false;
            const v = Number(bSlider.value);
            const links = v <= 0 ? 100 : Math.max(0, 100 - v);
            const rechts = v >= 0 ? 100 : Math.max(0, 100 + v);
            try { await postJson('/api/sonos/paar/balance', { pair_key: paar.key, links: links, rechts: rechts }); }
            catch (_) { meldung('Balance nicht setzbar.'); }
        });
        zeileBal.appendChild(bLabel);
        zeileBal.appendChild(bSlider);
        zeileBal.appendChild(bWert);
        box.appendChild(zeileBal);

        const aktionen = document.createElement('div');
        aktionen.className = 'sonos-paar-knoepfe';
        aktionen.appendChild(knopf('Nur L (3s)', 'Linke Seite 3 Sekunden allein hören', async () => {
            try {
                const d = await postJson('/api/sonos/paar/probe', { pair_key: paar.key, seite: 'L', sekunden: 3 });
                if (d && d.meldung) meldung(d.meldung);
            } catch (_) { meldung('Seiten-Probe fehlgeschlagen.'); }
        }));
        aktionen.appendChild(knopf('Nur R (3s)', 'Rechte Seite 3 Sekunden allein hören', async () => {
            try {
                const d = await postJson('/api/sonos/paar/probe', { pair_key: paar.key, seite: 'R', sekunden: 3 });
                if (d && d.meldung) meldung(d.meldung);
            } catch (_) { meldung('Seiten-Probe fehlgeschlagen.'); }
        }));
        mitglieder.forEach((m) => {
            const seite = m.side || '?';
            aktionen.appendChild(knopf('Blink ' + seite, 'Status-LED dieser Box 3× blinken lassen', async () => {
                try {
                    const d = await postJson('/api/sonos/blinken', { ip: m.ip, anzahl: 3 });
                    if (d && d.meldung) meldung(d.meldung);
                } catch (_) { meldung('LED-Blinken fehlgeschlagen.'); }
            }));
        });
        box.appendChild(aktionen);
        return box;
    }

    function gruppenRendern(stand) {
        const container = el('sonos-gruppen-liste');
        if (!container || zustand.schieberAktiv) return;
        const aktivEl = document.activeElement;
        if (aktivEl && container.contains(aktivEl) && aktivEl.type === 'range') return;

        while (container.firstChild) container.removeChild(container.firstChild);
        const gruppen = (stand && Array.isArray(stand.gruppen)) ? stand.gruppen : [];
        gruppen.forEach((g) => {
            const karte = document.createElement('div');
            karte.className = 'sonos-gruppe-karte';

            const kopf = document.createElement('div');
            kopf.className = 'sonos-gruppe-kopf';
            const titel = document.createElement('span');
            titel.textContent = g.label || g.name || g.koordinator_ip || 'Sonos';
            const status = document.createElement('span');
            status.textContent = g.transport || 'UNBEKANNT';
            kopf.appendChild(titel);
            kopf.appendChild(status);
            karte.appendChild(kopf);

            if (g.current_track) {
                const track = document.createElement('div');
                track.className = 'sonos-track';
                track.textContent = '♪ ' + g.current_track;
                karte.appendChild(track);
            }

            const zielId = g.uid || g.koordinator_ip || g.name;
            const gVol = (g.lautstaerke !== null && g.lautstaerke !== undefined) ? g.lautstaerke : 25;
            const sliderZeile = document.createElement('div');
            sliderZeile.className = 'sonos-slider-zeile';
            const sLabel = document.createElement('span');
            sLabel.textContent = 'Gruppe:';
            const sWert = document.createElement('span');
            sWert.textContent = gVol + ' %';
            const sInput = document.createElement('input');
            sInput.type = 'range';
            sInput.min = '0';
            sInput.max = '100';
            sInput.value = String(gVol);
            sInput.addEventListener('pointerdown', () => { zustand.schieberAktiv = true; });
            sInput.addEventListener('input', () => { sWert.textContent = sInput.value + ' %'; });
            sInput.addEventListener('change', async () => {
                zustand.schieberAktiv = false;
                try { await postJson('/api/sonos/lautstaerke', { ziel: zielId, wert: Number(sInput.value) }); }
                catch (_) { meldung('Gruppen-Lautstärke nicht setzbar.'); }
            });
            sliderZeile.appendChild(sLabel);
            sliderZeile.appendChild(sInput);
            sliderZeile.appendChild(sWert);
            karte.appendChild(sliderZeile);

            const paare = Array.isArray(g.paare) ? g.paare : [];
            paare.forEach((p) => karte.appendChild(paarKarteBauen(p)));
            container.appendChild(karte);
        });
    }

    function felderUebernehmen(stand) {
        if (!stand || !stand.ok) return;
        if (stand.modus && el('sonos-modus')) el('sonos-modus').value = stand.modus;
        if (stand.duck_ziel !== undefined && stand.duck_ziel !== null) el('sonos-duck-ziel').value = stand.duck_ziel;
        if (stand.schwelle !== undefined && stand.schwelle !== null) el('sonos-schwelle').value = stand.schwelle;
        if (stand.nachlauf_s !== undefined && stand.nachlauf_s !== null) el('sonos-nachlauf').value = stand.nachlauf_s;
        if (stand.rampe_s !== undefined && stand.rampe_s !== null && el('sonos-rampe')) {
            el('sonos-rampe').value = stand.rampe_s;
        }
        if (typeof stand.sprache_filter === 'boolean' && el('sonos-stimmfilter')) {
            el('sonos-stimmfilter').checked = stand.sprache_filter;
        }
        if (Array.isArray(stand.boxen) && stand.boxen.length && !el('sonos-boxen').value) {
            el('sonos-boxen').value = stand.boxen.join(', ');
        }
    }

    function wirkschwelleZeigen(stand) {
        el('sonos-wirkschwelle').textContent = (stand && stand.ok && stand.an)
            ? 'Wirkschwelle: ' + Number(stand.wirkschwelle || 0).toFixed(2).replace('.', ',') +
              ' · Grundpegel ' + Number(stand.floor || 0).toFixed(2).replace('.', ',') +
              ' · Ziel ' + Number(stand.duck_ziel || 0) +
              ' · Modus ' + (stand.modus || 'duck')
            : '';
    }

    async function standLaden(mitFeldern, erfrischen) {
        try {
            const url = API_BASE + '/api/sonos/stand' + (erfrischen ? '?erfrischen=true' : '');
            const res = await fetch(url, { cache: 'no-store' });
            const stand = await res.json();
            if (mitFeldern) felderUebernehmen(stand);
            zustand.an = !!stand.an;
            el('sonos-schalten').textContent = sonosKnopfText(zustand.an);
            meldung(stand.auto_verbunden && stand.meldung ? stand.meldung : sonosStatusText(stand));
            wirkschwelleZeigen(stand);
            el('sonos-geraete').textContent = sonosGeraeteText(stand);
            if (el('sonos-track')) el('sonos-track').textContent = sonosTrackText(stand);
            gruppenRendern(stand);
            if (zustand.an && !zustand.takt) sensorStarten();
        } catch (_) { meldung('Sonos-Status gerade nicht lesbar.'); }
    }

    function einstellungen() {
        return {
            modus: el('sonos-modus') ? el('sonos-modus').value : 'duck',
            duck_ziel: Number(el('sonos-duck-ziel').value || 15),
            schwelle: Number(el('sonos-schwelle').value || 0.06),
            nachlauf_s: Number(el('sonos-nachlauf').value || 2),
            rampe_s: el('sonos-rampe') ? Number(el('sonos-rampe').value || 0.8) : 0.8,
            sprache_filter: el('sonos-stimmfilter') ? !!el('sonos-stimmfilter').checked : true,
        };
    }

    async function schalten() {
        const ziel = !zustand.an;
        meldung(ziel ? 'Schalte ein …' : 'Schalte aus …');
        try {
            const stand = await postJson('/api/sonos/drop', Object.assign(einstellungen(), { an: ziel }));
            zustand.an = !!stand.an;
            el('sonos-schalten').textContent = sonosKnopfText(zustand.an);
            if (zustand.an) sensorStarten(); else sensorStoppen();
            meldung(sonosStatusText(stand));
            wirkschwelleZeigen(stand);
        } catch (_) { meldung('Schalten gerade nicht möglich.'); }
    }

    async function transportAktion(aktion) {
        try {
            const stand = await postJson('/api/sonos/transport', { aktion: aktion });
            if (stand && stand.fehler) meldung(stand.fehler);
            else {
                if (el('sonos-track')) el('sonos-track').textContent = sonosTrackText(stand);
                el('sonos-geraete').textContent = sonosGeraeteText(stand);
                gruppenRendern(stand);
            }
        } catch (_) { meldung('Sonos-Befehl fehlgeschlagen.'); }
    }

    async function boxenSpeichern() {
        const liste = el('sonos-boxen').value.split(',').map((s) => s.trim()).filter(Boolean);
        try {
            const rBox = await postJson('/api/sonos/boxen', { boxen: liste });
            if (rBox && rBox.detail) { meldung(rBox.detail); return; }
            await postJson('/api/sonos/drop', Object.assign(einstellungen(), { an: zustand.an }));
            meldung('Gespeichert.');
            standLaden(true);
        } catch (_) { meldung('Speichern gerade nicht möglich.'); }
    }

    async function boxenSuchen() {
        meldung('Suche Boxen im WLAN …');
        try {
            const d = await postJson('/api/sonos/suchen', { speichern: true });
            if (d && d.ok && Array.isArray(d.boxen) && d.boxen.length) {
                el('sonos-boxen').value = d.boxen.join(', ');
                meldung(d.meldung || (d.boxen.length + ' Box(en) automatisch gefunden und verbunden.'));
                if (d.gespeichert) standLaden(true, false);
            } else {
                meldung((d && (d.meldung || d.fehler)) || 'Keine Boxen gefunden.');
            }
        } catch (_) { meldung('Suche gerade nicht möglich.'); }
    }

    async function sensorStarten() {
        if (zustand.takt || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            if (!zustand.takt) meldung('Mikrofon ist hier nicht verfügbar.');
            return;
        }
        try {
            const strom = await navigator.mediaDevices.getUserMedia({
                audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
            });
            const kontext = new (window.AudioContext || window.webkitAudioContext)();
            const quelle = kontext.createMediaStreamSource(strom);
            const analyser = kontext.createAnalyser();
            analyser.fftSize = 1024;
            quelle.connect(analyser);
            zustand.strom = strom;
            zustand.kontext = kontext;
            zustand.analyser = analyser;
            zustand.puffer = new Float32Array(analyser.fftSize);
            zustand.takt = setInterval(messen, TAKT_MS);
            el('sonos-sensor-hinweis').hidden = false;
        } catch (problem) {
            meldung('Mikrofon nicht verfügbar (' + (problem && problem.name ? problem.name : 'Fehler') +
                '). Einmal erlauben, dann nochmal tippen.');
        }
    }

    function messen() {
        if (!zustand.analyser || !zustand.puffer) return;
        zustand.analyser.getFloatTimeDomainData(zustand.puffer);
        const filterAktiv = el('sonos-stimmfilter') ? !!el('sonos-stimmfilter').checked : true;
        let wert = 0;
        let istSprache = true;
        if (filterAktiv) {
            const analyse = sonosStimmeAnalysieren(zustand.puffer, zustand.kontext ? zustand.kontext.sampleRate : 44100);
            wert = analyse.pegel;
            istSprache = analyse.ist_sprache;
        } else {
            wert = sonosPegelAusWerten(zustand.puffer);
        }
        pegelZeigen(wert);
        fetch(API_BASE + '/api/sonos/pegel', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ wert: wert, ist_sprache: istSprache }), cache: 'no-store',
        }).catch(() => {});
    }

    function sensorStoppen() {
        if (zustand.takt) { clearInterval(zustand.takt); zustand.takt = null; }
        if (zustand.strom) { zustand.strom.getTracks().forEach((t) => t.stop()); zustand.strom = null; }
        if (zustand.kontext) { try { zustand.kontext.close(); } catch (_) { /* egal */ } zustand.kontext = null; }
        zustand.analyser = null;
        zustand.puffer = null;
        pegelZeigen(0);
        el('sonos-sensor-hinweis').hidden = true;
        wirkschwelleZeigen(null);
    }

    function oeffnen() {
        el('sonos-sheet').hidden = false;
        meldung('Suche Sonos-Boxen im WLAN …');
        standLaden(true, true);
        if (!zustand.taktStand) zustand.taktStand = setInterval(() => standLaden(false, false), STAND_MS);
    }

    function schliessen() {
        el('sonos-sheet').hidden = true;
        if (zustand.taktStand) { clearInterval(zustand.taktStand); zustand.taktStand = null; }
        // Der Sensor laeuft weiter (Handy liegt auf dem Tisch) — erst „Zuhoeren beenden" stoppt ihn.
    }

    window.sonosOeffnen = oeffnen;
    el('sonos-schalten').addEventListener('click', schalten);
    if (el('sonos-sofort-stopp')) el('sonos-sofort-stopp').addEventListener('click', () => transportAktion('stop_now'));
    if (el('sonos-prev')) el('sonos-prev').addEventListener('click', () => transportAktion('previous'));
    if (el('sonos-play-pause')) el('sonos-play-pause').addEventListener('click', () => transportAktion('toggle'));
    if (el('sonos-next')) el('sonos-next').addEventListener('click', () => transportAktion('next'));
    el('sonos-suchen').addEventListener('click', boxenSuchen);
    el('sonos-speichern').addEventListener('click', boxenSpeichern);
    el('sonos-close').addEventListener('click', schliessen);
})();
