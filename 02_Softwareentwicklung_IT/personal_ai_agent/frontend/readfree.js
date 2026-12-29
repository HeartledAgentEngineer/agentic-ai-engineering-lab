(() => {
    const el = id => document.getElementById('rf-' + id);
    if (!el('datei')) return;
    let lauf = 0, stimme = 0, teile = [], position = 0;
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
    async function lade(weg, daten) {
        const id = ++lauf;
        window.readfreeStopp();
        teile = [];
        position = 0;
        el('steuerung').hidden = true;
        el('text').replaceChildren();
        el('treffer').replaceChildren();
        status('Lade …');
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
            if (weg === 'suche') {
                if (wert.length === 1) return lade('cloud', {fileid:wert[0].fileid});
                status(wert.length ? 'PDF auswählen' : 'Keine PDF im Hauptordner gefunden.');
                for (const t of wert) {
                    const b = document.createElement('button');
                    b.textContent = t.name;
                    b.onclick = () => lade('cloud', {fileid:t.fileid});
                    el('treffer').append(b);
                }
                return;
            }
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
        } catch (_e) {
            if (id === lauf) status('Laden fehlgeschlagen. Verbindung prüfen.');
        }
    }
    el('datei').onchange = e => {
        const f = e.target.files[0];
        if (f) lade('lokal', f);
        e.target.value = '';
    };
    el('suche').onsubmit = e => { e.preventDefault(); lade('suche', {begriff:el('frage').value.trim()}); };
    el('lesen').onclick = () => { stopp(); lies(position, stimme); };
    el('stopp').onclick = stopp;
    window.readfreeBefehl = text => {
        const m = /^(?:paul[,\s]+)?(?:suche?|öffne|finde)\s+(?:die\s+)?pdf\s+(.+)/i.exec(String(text).trim());
        if (!m) return false;
        appAktiviereTab('readfree');
        el('frage').value = m[1].trim();
        lade('suche', {begriff:el('frage').value});
        return true;
    };
})();
