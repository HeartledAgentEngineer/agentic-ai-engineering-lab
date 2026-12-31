// android_steuerung.js — Bestaetigungs-Karte fuer sichere Android-Steuerung (#65).
// Reines DOM (nur textContent); fuehrt ohne ausdruecklichen Klick auf „Ausführen“ niemals einen API-Aufruf aus.
(function () {
    'use strict';

    const ERLAUBTE_UNTERAKTIONEN = {
        lautstaerke_setzen(p) {
            const stufe = Number(p.stufe);
            if (!Number.isInteger(stufe) || stufe < 0 || stufe > 15) return null;
            const stream = String(p.stream || 'medien').trim().toLowerCase();
            if (!['medien', 'klingelton', 'wecker'].includes(stream)) return null;
            return {
                parameter: { stream, stufe },
                text: `Handy-Lautstärke (${stream}) auf ${stufe} stellen`,
            };
        },
        musik_steuern(p) {
            const befehl = String(p.befehl || '').trim().toLowerCase();
            if (!['play_pause', 'weiter', 'zurueck', 'stopp'].includes(befehl)) return null;
            return {
                parameter: { befehl },
                text: `Musik am Handy steuern (${befehl})`,
            };
        },
        helligkeit_setzen(p) {
            const wert = Number(p.wert);
            if (!Number.isInteger(wert) || wert < 10 || wert > 255) return null;
            return {
                parameter: { wert },
                text: `Handy-Helligkeit auf ${wert} stellen`,
            };
        },
        bildschirm_timeout_setzen(p) {
            const sekunden = Number(p.sekunden);
            if (![15, 30, 60, 120, 300, 600].includes(sekunden)) return null;
            return {
                parameter: { sekunden },
                text: `Bildschirm-Timeout auf ${sekunden} Sekunden stellen`,
            };
        },
    };

    function _apiBasis() {
        return (typeof API_BASE === 'string') ? API_BASE : '';
    }

    function _kopfzeilen() {
        return { 'Content-Type': 'application/json' };
    }

    /**
     * Zeigt eine reine Bestaetigungs-Karte fuer eine erlaubte Android-Steueraktion.
     * Fuehrt NICHTS aus, solange der Nutzer nicht ausdruecklich auf „Ausführen“ klickt.
     */
    function androidSteuernVorschlagen(params, container) {
        if (!params || typeof params !== 'object') return false;
        const unteraktion = String(params.unteraktion || params.aktion || '').trim().toLowerCase();
        const pruefer = ERLAUBTE_UNTERAKTIONEN[unteraktion];
        if (!pruefer) return false;
        const geprueft = pruefer(params);
        if (!geprueft) return false;

        if (typeof document === 'undefined') return false;
        const zielBox = container || document.getElementById('messages');
        if (!zielBox) return false;

        const karte = document.createElement('div');
        karte.className = 'android-steuern-karte';
        karte.setAttribute('role', 'region');
        karte.setAttribute('aria-label', 'Handy-Steuerung bestätigen');
        karte.style.cssText = 'margin:8px 0;padding:12px;border-radius:10px;background:#14271e;border:1px solid #2e8b57';

        const titel = document.createElement('div');
        titel.className = 'android-steuern-titel';
        titel.textContent = 'Handy-Steuerung (Bestätigung nötig): ' + geprueft.text;
        titel.style.cssText = 'font-weight:600;margin-bottom:8px';

        const status = document.createElement('div');
        status.className = 'android-steuern-status';
        status.textContent = 'Noch nicht ausgeführt.';
        status.style.cssText = 'font-size:0.85rem;color:#9ad6b5;margin-bottom:8px';

        const knopfZeile = document.createElement('div');
        knopfZeile.style.cssText = 'display:flex;gap:8px;flex-wrap:wrap';

        const okBtn = document.createElement('button');
        okBtn.type = 'button';
        okBtn.className = 'android-steuern-ok';
        okBtn.textContent = 'Ausführen';
        okBtn.style.cssText = 'min-height:44px;padding:8px 14px;border-radius:8px;border:none;background:#2e8b57;color:#fff;font-weight:600;cursor:pointer';

        const abbrBtn = document.createElement('button');
        abbrBtn.type = 'button';
        abbrBtn.className = 'android-steuern-abbruch';
        abbrBtn.textContent = 'Abbrechen';
        abbrBtn.style.cssText = 'min-height:44px;padding:8px 14px;border-radius:8px;border:1px solid #567;background:transparent;color:inherit;cursor:pointer';

        let erledigt = false;
        const sperren = () => {
            erledigt = true;
            okBtn.disabled = true;
            abbrBtn.disabled = true;
        };

        abbrBtn.addEventListener('click', () => {
            if (erledigt) return;
            sperren();
            status.textContent = 'Abgebrochen — nichts ausgeführt.';
        });

        okBtn.addEventListener('click', async () => {
            if (erledigt) return;
            sperren();
            status.textContent = 'Führe aus …';
            try {
                const res = await fetch(_apiBasis() + '/api/android/aktion', {
                    method: 'POST',
                    headers: _kopfzeilen(),
                    body: JSON.stringify({
                        aktion: unteraktion,
                        parameter: geprueft.parameter,
                        bestaetigt: true,
                    }),
                });
                const daten = await res.json().catch(() => ({}));
                if (res.ok && daten && daten.status === 'ausgefuehrt') {
                    status.textContent = 'Ausgeführt' + (daten.ausgabe ? ': ' + daten.ausgabe : '.');
                } else {
                    status.textContent = 'Nicht ausgeführt: ' + (daten.detail || daten.hinweis || ('HTTP ' + res.status));
                }
            } catch (_err) {
                status.textContent = 'Verbindungsfehler — Aktion nicht bestätigt.';
            }
        });

        knopfZeile.appendChild(okBtn);
        knopfZeile.appendChild(abbrBtn);
        karte.appendChild(titel);
        karte.appendChild(status);
        karte.appendChild(knopfZeile);
        if (typeof window !== 'undefined' && typeof window.appAktiviereTab === 'function') {
            window.appAktiviereTab('chat');
        }
        zielBox.appendChild(karte);
        if (typeof karte.scrollIntoView === 'function') {
            karte.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
        return true;
    }

    if (typeof window !== 'undefined') {
        window.androidSteuernVorschlagen = androidSteuernVorschlagen;
    }
}());
