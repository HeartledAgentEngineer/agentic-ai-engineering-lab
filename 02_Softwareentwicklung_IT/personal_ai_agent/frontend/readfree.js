(() => {
    const el = id => document.getElementById('rf-' + id);
    if (!el('datei')) return;
    let lauf = 0, stimme = 0, teile = [], position = 0, vorlesen = false, offen = 0;
    const status = text => { el('status').textContent = text; };
    let warteAbbruch;
    let auftrag, player, quelle;
    function freigeben() {
        if (player) {
            player.onended = player.onerror = null;
            player.pause();
            player = null;
        }
        if (quelle) URL.revokeObjectURL(quelle);
        quelle = null;
    }
    function stopp() {
        auftrag?.abort();
        auftrag = null;
        freigeben();
        warteAbbruch?.();
        stimme++;
        if (window.HeyReader) window.HeyReader.stop();
        else window.speechSynthesis?.cancel();
    }
    window.readfreeStopp = () => { if (teile.length) stopp(); };
    function lies(i, nr) {
        if (nr !== stimme) return;
        const teil = teile[i];
        if (!teil) { position = 0; status('Zu Ende gelesen.'); return; }
        position = i;
        const p = document.getElementById('rf-' + teil.id);
        el('text').querySelector('.aktiv')?.classList.remove('aktiv');
        p.classList.add('aktiv');
        p.scrollIntoView({block:'center'});
        status('Seite ' + teil.seite);
        const weiter = ok => {
            if (nr !== stimme) return;
            if (ok) lies(i + 1, nr);
            else status('Keine lokale Stimme verfügbar.');
        };
        if (window.HeyReader) {
            window.readfreeFertig = (id, ok) => { if (id === nr + '-' + i) weiter(ok); };
            window.HeyReader.speak(teil.text, nr + '-' + i);
            return;
        }
        const motor = window.speechSynthesis;
        if (!motor) return weiter(false);
        const deutsch = () => motor.getVoices().find(v => v.localService && /^de(-|$)/i.test(v.lang));
        const sprich = lokal => {
            const s = new SpeechSynthesisUtterance(teil.text);
            s.voice = lokal;
            s.onend = () => weiter(true);
            s.onerror = () => weiter(false);
            motor.speak(s);
        };
        const lokal = deutsch();
        if (lokal) return sprich(lokal);
        status('Lokale deutsche Stimme wird gesucht …');
        const aufraeumen = () => {
            clearTimeout(timer);
            motor.removeEventListener('voiceschanged', pruefen);
            warteAbbruch = null;
        };
        const pruefen = () => {
            if (warteAbbruch !== aufraeumen) return;
            const stimmeDa = deutsch();
            if (!stimmeDa) return;
            aufraeumen();
            sprich(stimmeDa);
        };
        const timer = setTimeout(() => {
            if (warteAbbruch !== aufraeumen) return;
            aufraeumen();
            const letzte = deutsch();
            if (letzte) sprich(letzte);
            else weiter(false);
        }, 3000);
        warteAbbruch = aufraeumen;
        motor.addEventListener('voiceschanged', pruefen);
        pruefen();
    }
    /** Trefferliste oder, bei einem klaren Treffer, gleich das PDF. Fragt nach, solange die Ordner noch eingelesen werden. */
    function treffer(wert, daten, id) {
        const genau = wert.treffer.filter(t => t.genau);
        // Entsteht das Verzeichnis gerade erst, können weitere passende PDFs folgen: zeigen, aber nicht von selbst öffnen.
        const klar = wert.erster ? null : genau.length === 1 ? genau[0] : wert.treffer.length === 1 ? wert.treffer[0] : null;
        if (klar) return lade('cloud', {fileid:klar.fileid});
        const weiter = wert.laeuft && (wert.erster || !wert.treffer.length);
        if (weiter) setTimeout(() => { if (id === lauf) lade('suche', {...daten, nachfrage:true}, true); }, 2000);
        status(weiter ? 'Ich lese deine Cloud-Ordner ein, bisher ' + wert.fertig + '. Das dauert ein paar Minuten.'
            : wert.treffer.length ? 'PDF auswählen'
                : 'Kein passendes PDF in der Cloud gefunden.' + (wert.teilweise ? ' Sehr tief liegende Ordner sind nicht dabei.' : ''));
        el('treffer').replaceChildren();
        for (const t of wert.treffer) {
            const b = document.createElement('button');
            const ort = document.createElement('small');
            b.textContent = t.name;
            ort.textContent = [t.ordner || 'Hauptordner', t.datum.split('-').reverse().join('.')].filter(Boolean).join(' · ');
            b.append(ort);
            b.onclick = () => lade('cloud', {fileid:t.fileid});
            el('treffer').append(b);
        }
    }
    /** Vorschau der Änderung. Gespeichert wird nur über den Knopf und immer als neue Datei neben dem Original (#851). */
    async function aendern(satz) {
        const id = ++lauf, fileid = offen, feld = el('vorschau');
        stopp();
        feld.hidden = true;
        feld.replaceChildren();
        const zeile = text => {
            const p = document.createElement('p');
            p.textContent = text;
            feld.append(p);
        };
        const knopf = (text, tun) => {
            const b = document.createElement('button');
            b.textContent = text;
            b.onclick = tun;
            feld.append(b);
            return b;
        };
        const frage = async (weg, daten) => {
            const r = await fetch('/api/readfree/aendern/' + weg, {method:'POST', cache:'no-store',
                headers:{'Content-Type':'application/json'}, body:JSON.stringify(daten)});
            const wert = await r.json();
            if (r.ok) return wert;
            status(typeof wert.detail === 'string' ? wert.detail : wert.detail?.text || 'Ändern fehlgeschlagen.');
            return null;
        };
        status('Ich bereite die Vorschau vor …');
        try {
            const v = await frage('vorschau', {fileid, satz});
            if (!v || id !== lauf) return;
            v.schritte.forEach(zeile);
            const bleibt = new Set(v.folge.map(e => e[0]));
            for (let n = 1; n <= v.vorher; n++) {
                const anfang = bleibt.has(n) ? '' : teile.find(t => t.seite === n)?.text;
                if (anfang) zeile('Weg fällt Seite ' + n + ': „' + anfang.slice(0, 60) + (anfang.length > 60 ? ' …' : '') + '“');
            }
            const seiten = v.nachher ?? v.folge.length;      // „nachher“ nur beim Ergänzen, dort bleibt die Reihenfolge
            if (seiten !== v.vorher || v.nachher === undefined) zeile('Neue Fassung: ' + seiten + ' statt ' + v.vorher + ' Seiten.'
                + (v.nachher === undefined ? ' Reihenfolge: ' + v.folge.map(e => e[0]).join(', ') : ''));
            v.hinweise.forEach(zeile);
            const ja = knopf('Neue Fassung speichern', async () => {
                if (ja.disabled) return;
                ja.disabled = nein.disabled = true;       // Der Auftrag läuft schon, „nichts gespeichert“ wäre falsch
                status('Speichere …');
                try {
                    const neu = await frage('speichern', {fileid, satz, pruefsumme:v.pruefsumme});
                    if (!neu || id !== lauf) return;
                    feld.hidden = true;
                    await lade('cloud', {fileid:neu.fileid});
                    status('Gespeichert als „' + neu.name + '“ im selben Ordner. Das Original ist unverändert.');
                } catch (_e) {
                    if (id === lauf) status('Verbindung abgebrochen. Sieh im Ordner nach, ob die neue Fassung da ist. Das Original ist unverändert.');
                }
            });
            const nein = knopf('Verwerfen', () => { if (nein.disabled) return; ++lauf; feld.hidden = true; status('Verworfen, nichts gespeichert.'); });
            feld.hidden = false;
            status('Vorschau prüfen. Gespeichert ist noch nichts.');
        } catch (_e) {
            if (id === lauf) status('Ändern fehlgeschlagen. Verbindung prüfen.');
        }
    }
    async function lade(weg, daten, still) {
        const id = ++lauf;
        offen = 0;
        el('aendern').hidden = true;
        el('vorschau').hidden = true;
        window.readfreeStopp();
        teile = [];
        position = 0;
        el('steuerung').hidden = true;
        el('text').replaceChildren();
        if (weg === 'lokal') vorlesen = false;
        if (!still) {
            el('treffer').replaceChildren();
            status('Lade …');
        }
        try {
            const lokal = weg === 'lokal';
            if (lokal && daten.size > 64 * 1024 * 1024) { status('PDF zu groß: höchstens 64 MB.'); return; }
            const r = await fetch('/api/readfree/' + weg, {method:'POST', cache:'no-store',
                headers:{'Content-Type':lokal ? 'application/pdf' : 'application/json'},
                body: lokal ? daten : JSON.stringify(daten)});
            const wert = await r.json();
            if (id !== lauf) return;
            if (!r.ok) {
                const text = typeof wert.detail === 'string' ? wert.detail : wert.detail?.text || 'Laden fehlgeschlagen.';
                const scan = weg === 'cloud' && /Scan/.test(text);      // nicht vorlesbar, Seiten drehen geht trotzdem
                if (scan) {
                    offen = daten.fileid;
                    el('aendern').hidden = false;
                }
                status(text + (scan ? ' Seiten ändern geht trotzdem.' : ''));
                return;
            }
            if (weg === 'suche') return treffer(wert, daten, id);
            teile = wert.abschnitte;
            teile.forEach((a,i) => {
                const p = document.createElement('p');
                p.id = 'rf-' + a.id;
                p.textContent = a.text;
                p.onclick = () => { stopp(); position = i; status('Start ab Seite ' + a.seite); };
                el('text').append(p);
            });
            el('steuerung').hidden = false;
            if (weg === 'cloud') {                       // vom Gerät gewählte Dateien haben keinen Ort zum Speichern
                offen = daten.fileid;
                el('aendern').hidden = false;
            }
            status('Absatz antippen, um den Start zu wählen.');
            // Im Gespräch würde Orbi die Vorlesestimme mithören.
            if (vorlesen && !window.liveVoiceClient?.isCallActive) el('lesen').onclick();
            else if (vorlesen) status('Zum Vorlesen das Gespräch beenden und Vorlesen antippen.');
            vorlesen = false;
        } catch (_e) {
            if (id === lauf) status('Laden fehlgeschlagen. Verbindung prüfen.');
        }
    }
    el('datei').onchange = e => {
        const f = e.target.files[0];
        if (f) lade('lokal', f);
        e.target.value = '';
    };
    el('suche').onsubmit = e => { e.preventDefault(); vorlesen = false; lade('suche', {begriff:el('frage').value.trim()}); };
    el('aendern').onsubmit = e => { e.preventDefault(); aendern(el('auftrag').value.trim()); };
    el('lesen').onclick = () => { stopp(); lies(position, stimme); };
    el('stopp').onclick = stopp;
    async function routerLesen(i, nr) {
        if (nr !== stimme) return;
        if (!teile[i]) { position = 0; status('Zu Ende gelesen.'); return; }
        position = i;
        let ende = i + 1;
        let text = teile[i].text;
        while (teile[ende] && teile[ende].seite === teile[i].seite && text.length + 1 + teile[ende].text.length <= 1800) {
            text += ' ' + teile[ende++].text;
        }
        status('OpenRouter · Seite ' + teile[i].seite + ' wird geladen …');
        auftrag = new AbortController();
        const fehler = () => {
            if (nr !== stimme) return;
            stopp();
            status('Vorlesen unterbrochen. Bitte Vorleseschlüssel und Verbindung prüfen.');
        };
        try {
            const r = await fetch('/api/readfree/vorlesen', {
                method: 'POST', cache: 'no-store', signal: auftrag.signal,
                headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text})
            });
            if (nr !== stimme) return;
            if (r.status === 503) { status('Separater OpenRouter-Vorleseschlüssel fehlt.'); return; }
            if (!r.ok) return fehler();
            const blob = await r.blob();
            if (nr !== stimme) return;
            quelle = URL.createObjectURL(blob);
            player = new Audio(quelle);
            player.onerror = fehler;
            player.onended = () => {
                if (nr !== stimme) return;
                freigeben();
                routerLesen(ende, nr);
            };
            const p = document.getElementById('rf-' + teile[i].id);
            el('text').querySelector('.aktiv')?.classList.remove('aktiv');
            p.classList.add('aktiv');
            p.scrollIntoView({block:'center'});
            status('OpenRouter · Seite ' + teile[i].seite);
            await player.play();
        } catch (_) { fehler(); }
    }
    el('router').onclick = () => {
        if (!teile.length) return;
        const zahl = teile.slice(position).reduce((sum, a) => sum + a.text.length, 0);
        if (!window.confirm('Ab Seite ' + teile[position].seite + ' rund ' + zahl.toLocaleString('de-DE') +
            ' Zeichen abschnittsweise an OpenRouter und den Sprachanbieter senden? Kosten über den Vorleseschlüssel. Stopp verhindert weitere Anfragen.')) return;
        stopp();
        routerLesen(position, stimme);
    };
    window.readfreeSuchen = (begriff, laut) => {
        if (typeof begriff !== 'string' || !begriff.trim()) return false;
        appAktiviereTab('readfree');
        el('frage').value = begriff.trim();
        vorlesen = laut === true;
        lade('suche', {begriff:el('frage').value});
        return true;
    };
    window.readfreeAendern = satz => {
        if (!offen || typeof satz !== 'string') return false;      // ohne offenes Cloud-PDF ist kein PDF gemeint
        appAktiviereTab('readfree');
        el('auftrag').value = satz;
        aendern(satz);
        return true;
    };
    /** Getippter Satz: Ob er ein Befehl ist, entscheidet dieselbe Erkennung wie beim Sprechen (sprachbefehl_service.py). */
    window.readfreeBefehl = async text => {
        // Feldwerte und Notizen für das offene PDF gehen nie in den Chat, auch wenn der Satz nicht verstanden wird (#851).
        if (offen && typeof text === 'string' && /\b(?:formular)?feld\b|\bkästchen\b|\b(?:kreuze?|notiere?)\b|\bnotiz\b.*\bseite\b|\bseite\b.*\bnotiz\b/i.test(text)) {
            return window.readfreeAendern(text);
        }
        if (typeof text !== 'string' || text.length > 500 || !/pdf|cloud/i.test(text) && !(offen && /seite/i.test(text))) return false;
        try {
            const r = await fetch('/api/voice/befehl', {method:'POST', headers:{'Content-Type':'application/json'},
                body:JSON.stringify({text})});
            const b = r.ok ? await r.json() : {};
            if (b.aktion === 'pdf_aendern') return window.readfreeAendern(b.parameter.satz);
            return b.aktion === 'pdf_suchen' && window.readfreeSuchen(b.parameter.begriff, b.parameter.vorlesen);
        } catch (_e) {
            return false;
        }
    };
})();
