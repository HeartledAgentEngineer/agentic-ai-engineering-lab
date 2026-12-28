// Neue WhatsApp-Nachrichten (Issue #519): Schalter im Checks-Fenster. Mitlesen und Übergeben macht allein die Android-App.
(function () {
    'use strict';
    const bruecke = window.HeyAgentMeldungen;
    const knopf = document.getElementById('meldungen');
    if (!bruecke || !knopf) return;             // im Browser am PC gibt es diese Brücke nicht

    function zeigen(an) {
        let stand;
        try { stand = JSON.parse(bruecke.stand()); } catch (_) { return; }
        if (typeof an === 'boolean') stand.an = an;   // die App schaltet leicht verzögert
        const name = 'Neue WhatsApp-Nachrichten mitlesen';
        knopf.textContent = !stand.an ? `${name}: aus`
            : stand.zugriff ? `✓ ${name} · ${stand.anzahl} aus den letzten 12 Stunden`
                : `${name} · Benachrichtigungszugriff in Android fehlt noch`;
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
