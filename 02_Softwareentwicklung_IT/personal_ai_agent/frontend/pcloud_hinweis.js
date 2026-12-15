/**
 * Abgelaufener pCloud-Zugang als Hinweis (#287, 07.12.2026).
 *
 * Befund: Ein widerrufener pCloud-Schlüssel ließ in der ganzen App alle
 * Vorschaubilder leer – ohne Meldung. Die Bilder laden per fetch → Blob →
 * ObjectURL (app.js fotoBildLaden, erzaehlen.js, gruppen_quiz.js); ein
 * <img>-Fehler entsteht dabei nicht. Deshalb legt sich dieses Modul als Hülle
 * um window.fetch: Scheitert ein /api/-Abruf mit Status ≥ 500, fragt es
 * höchstens alle 10 Minuten /api/cloud/status. Meldet das Backend den Code
 * "pcloud_anmeldung_ungueltig", erscheint eine schließbare Leiste.
 *
 * Die Hülle gibt jede Antwort unverändert zurück. Wird vor app.js geladen;
 * die Statusprüfung läuft über das AKTUELLE window.fetch, damit die
 * API-Key-Hülle aus app.js mitläuft. Die Leiste entsteht nur aus
 * createElement/textContent, nie aus HTML-Zeichenketten.
 */
const PRUEF_ABSTAND_MS = 10 * 60 * 1000;
const ANMELDUNG_CODE = 'pcloud_anmeldung_ungueltig';
const STATUS_PFAD = '/api/cloud/status';
const STANDARD_TEXT = 'pCloud-Zugang abgelaufen – am PC tools/pcloud/pcloud_token_erneuern.py '
    + 'ausführen und den Schlüssel aufs Handy übertragen.';

function _herkunft() {
    return (typeof location !== 'undefined' && location.origin) ? location.origin : null;
}

function _pfadVon(url, herkunft) {
    const roh = (url && typeof url === 'object' && 'url' in url) ? url.url : url;
    const text = String(roh || '');
    if (text.startsWith('/')) return text;
    try {
        const u = new URL(text);
        if (!herkunft || u.origin !== herkunft) return '';   // nur unser eigenes Backend
        return u.pathname + u.search;
    } catch (e) {
        return '';
    }
}

/** Löst ein gescheiterter Abruf die Statusprüfung aus? */
function istAusloeser(url, status, herkunft = _herkunft()) {
    const pfad = _pfadVon(url, herkunft);
    if (!pfad.startsWith('/api/')) return false;
    if (pfad.split('?')[0] === STATUS_PFAD) return false;
    return Number(status) >= 500;
}

/** Drosselung: höchstens eine Prüfung je 10 Minuten. */
function sollPruefen(jetzt, letztePruefung) {
    return letztePruefung === null || letztePruefung === undefined
        || jetzt - letztePruefung >= PRUEF_ABSTAND_MS;
}

/** Hinweistext aus dem JSON-Körper von /api/cloud/status — oder null. */
function hinweisAusAntwort(koerper) {
    if (!koerper || typeof koerper !== 'object') return null;
    const detail = koerper.detail;
    if (!detail || typeof detail !== 'object' || detail.code !== ANMELDUNG_CODE) return null;
    const text = (typeof detail.text === 'string' && detail.text.trim()) ? detail.text.trim() : STANDARD_TEXT;
    return text.length > 300 ? text.slice(0, 299) + '…' : text;
}

/** Gedrosselter Auslöser: ruft pruefen() höchstens alle 10 Minuten. */
function drossel(uhr, pruefen) {
    let letzte = null;
    return function ausloesen() {
        const jetzt = uhr();
        if (!sollPruefen(jetzt, letzte)) return;
        letzte = jetzt;            // VOR dem Abruf setzen, sonst Schleife
        pruefen();
    };
}

/** Hülle um ein fetch: gleiche Antwort, bei ≥ 500 auf /api/ gedrosselt prüfen. */
function fetchHuelle(basis, optionen) {
    const ausloesen = optionen.ausloesen || drossel(optionen.uhr, optionen.pruefen);
    return function (url, init) {
        return basis(url, init).then((antwort) => {
            if (antwort && !antwort.ok && istAusloeser(url, antwort.status)) {
                try { ausloesen(); } catch (e) { /* Hinweis darf nie stören */ }
            }
            return antwort;
        });
    };
}

(function () {
    if (typeof window === 'undefined' || typeof document === 'undefined' || !window.fetch) return;

    let geschlossen = false;

    function zeigeLeiste(text) {
        if (geschlossen || document.getElementById('pcloud-hinweis')) return;
        const leiste = document.createElement('div');
        leiste.id = 'pcloud-hinweis';
        leiste.setAttribute('role', 'alert');
        const satz = document.createElement('span');
        satz.className = 'pcloud-hinweis-text';
        satz.textContent = '☁️ ' + text;
        const zu = document.createElement('button');
        zu.id = 'pcloud-hinweis-schliessen';
        zu.type = 'button';
        zu.setAttribute('aria-label', 'Hinweis schließen');
        zu.textContent = '✕';
        zu.addEventListener('click', () => {
            geschlossen = true;
            leiste.remove();
        });
        leiste.appendChild(satz);
        leiste.appendChild(zu);
        document.body.appendChild(leiste);
    }

    function statusPruefen() {
        window.fetch(STATUS_PFAD)
            .then((r) => (r.ok ? null : r.json().catch(() => null)))
            .then((koerper) => {
                const text = hinweisAusAntwort(koerper);
                if (text) zeigeLeiste(text);
            })
            .catch(() => { /* offline: kein Hinweis */ });
    }

    const ausloesen = drossel(() => Date.now(), statusPruefen);
    window.fetch = fetchHuelle(window.fetch.bind(window), { ausloesen });

    // Bilder, die direkt per src laden (Vollansicht /api/cloud/datei).
    document.addEventListener('error', (ereignis) => {
        const ziel = ereignis.target;
        if (ziel && ziel.tagName === 'IMG' && istAusloeser(ziel.src, 500)) ausloesen();
    }, true);
})();
