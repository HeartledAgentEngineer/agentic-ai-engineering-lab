(() => {
    const el = id => document.getElementById('rf-' + id);
    if (!el('datei')) return;
    let lauf = 0, stimme = 0, teile = [], position = 0, vorlesen = false;
    const status = text => { el('status').textContent = text; };
    function stopp() {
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
        const lokal = window.speechSynthesis?.getVoices().find(v => v.localService && /^de/i.test(v.lang));
        if (!lokal) return weiter(false);
        const s = new SpeechSynthesisUtterance(teil.text);
        s.voice = lokal;
        s.onend = () => weiter(true);
        s.onerror = () => weiter(false);
        window.speechSynthesis.speak(s);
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
    async function lade(weg, daten, still) {
        const id = ++lauf;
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
            if (lokal && daten.size > 8388608) { status('PDF zu groß: höchstens 8 MB.'); return; }
            const r = await fetch('/api/readfree/' + weg, {method:'POST', cache:'no-store',
                headers:{'Content-Type':lokal ? 'application/pdf' : 'application/json'},
                body: lokal ? daten : JSON.stringify(daten)});
            const wert = await r.json();
            if (id !== lauf) return;
            if (!r.ok) {
                status(typeof wert.detail === 'string' ? wert.detail : wert.detail?.text || 'Laden fehlgeschlagen.');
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
    el('lesen').onclick = () => { stopp(); lies(position, stimme); };
    el('stopp').onclick = stopp;
    window.readfreeSuchen = (begriff, laut) => {
        if (typeof begriff !== 'string' || !begriff.trim()) return false;
        appAktiviereTab('readfree');
        el('frage').value = begriff.trim();
        vorlesen = laut === true;
        lade('suche', {begriff:el('frage').value});
        return true;
    };
    /** Getippter Satz: Ob er ein Befehl ist, entscheidet dieselbe Erkennung wie beim Sprechen (sprachbefehl_service.py). */
    window.readfreeBefehl = async text => {
        if (typeof text !== 'string' || text.length > 200 || !/pdf|cloud/i.test(text)) return false;
        try {
            const r = await fetch('/api/voice/befehl', {method:'POST', headers:{'Content-Type':'application/json'},
                body:JSON.stringify({text})});
            const b = r.ok ? await r.json() : {};
            return b.aktion === 'pdf_suchen' && window.readfreeSuchen(b.parameter.begriff, b.parameter.vorlesen);
        } catch (_e) {
            return false;
        }
    };
})();
