// Backend-Wache (Issue #17): Schalter im Checks-Fenster. Nachsehen und Starten macht allein die Android-App.
(function () {
    'use strict';
    const bruecke = window.HeyAgentWache;
    const knopf = document.getElementById('backend-wache');
    if (!bruecke || !knopf) return;             // im Browser am PC gibt es diese Brücke nicht

    const uhrzeit = (ms) => new Date(ms).toLocaleString('de-DE',
        { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

    function zeigen(an) {
        let stand;
        try { stand = JSON.parse(bruecke.stand()); } catch (_) { return; }
        if (typeof an === 'boolean') stand.an = an;   // die App schaltet leicht verzögert
        const teile = [stand.an ? '✓ Backend stündlich prüfen und neu starten' : 'Backend stündlich prüfen und neu starten: aus'];
        if (stand.an && stand.ergebnis === 'NICHT_MOEGLICH') teile.push('letzter Start nicht möglich');
        if (stand.neustart_ms) teile.push(`${stand.neustarts}-mal angestoßen, zuletzt ${uhrzeit(stand.neustart_ms)}`);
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
