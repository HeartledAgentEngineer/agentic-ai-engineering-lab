// Weckwort (Issue #11): Schalter im Checks-Fenster und Gesprächsbeginn nach „Hey Orbi“. Das Zuhören macht allein die Android-App.
(function () {
    'use strict';
    /** Die Frage, die direkt nach dem Weckwort gesprochen wurde (PCM16, 16 kHz), sonst null. */
    function frageLesen(base64) {
        try {
            const roh = atob(base64 || '');
            return roh ? Uint8Array.from(roh, z => z.charCodeAt(0)).buffer : null;
        } catch (_) { return null; }
    }

    // Die App ruft das auf, sobald nach dem Weckwort die Seite steht und die Frage zu Ende gesprochen ist.
    window.orbiWeckwortGehoert = (base64) => {
        const client = window.liveVoiceClient;
        if (!client || client.isCallActive) return false;
        // Ohne carMode gilt der Auto-Schalter des Nutzers: Das Telefonbild verdeckt sonst den Chat (Issue #763).
        client.startCall({ frage: frageLesen(base64) });
        return true;
    };

    const bruecke = window.HeyAgentWeckwort;
    const knopf = document.getElementById('weckwort');
    if (!bruecke || !knopf) return;             // im Browser am PC gibt es diese Brücke nicht

    function zeigen(an) {
        let stand;
        try { stand = JSON.parse(bruecke.stand()); } catch (_) { return; }
        if (typeof an === 'boolean') stand.an = an;   // die App schaltet leicht verzögert
        const teile = [stand.an ? '✓ Auf „Hey Orbi“ hören' : 'Auf „Hey Orbi“ hören: aus'];
        if (stand.an && !stand.mikrofon) teile.push('Mikrofon noch nicht erlaubt');
        else if (stand.an && typeof an !== 'boolean' && !stand.laeuft) teile.push('läuft gerade nicht, App neu öffnen');
        else if (stand.an && !stand.nach_vorn) teile.push('nach dem Weckwort die Meldung antippen');
        if (stand.treffer) teile.push(`${stand.treffer}-mal gehört`);
        knopf.textContent = teile.join(' · ');
        knopf.setAttribute('aria-pressed', String(!!stand.an));
        knopf.hidden = false;
    }

    knopf.addEventListener('click', () => {
        const an = knopf.getAttribute('aria-pressed') !== 'true';
        bruecke.schalten(an);
        zeigen(an);
    });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) zeigen(); });
    zeigen();
}());
