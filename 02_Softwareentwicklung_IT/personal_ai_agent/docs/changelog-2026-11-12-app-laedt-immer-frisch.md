# Changelog: App lädt nach jedem App-Update frisch vom Server (12.11.2026)

**Anlass (am Gerät):** Nach dem Pull blieb der neue Bericht-Knopf beim Test
unerreichbar. Die Vermutung „Cache zeigt alte Dateien" ließ sich **nicht
belegen** — der Service Worker lädt HTML/JS/CSS bereits netz-first (v11+), und
die frische CSS war nachweislich geladen (`min-height: 0` im gerenderten
Stylesheet messbar). Der Fix bleibt trotzdem sinnvoll und wird hier ehrlich als
**Absicherung** geführt: Mit `?frisch=<versionCode>` lädt jede App-Version die
Startseite garantiert am Cache vorbei — unabhängig von WebView- und
Service-Worker-Regeln, für alle künftigen Deployments.

**Fix:** Die App hängt beim Laden die eigene Version als Query an
(`/?frisch=<versionCode>`, `AlltagErinnerungRegel.frischeUrl`). Jede
App-Version lädt die Startseite damit sicher frisch; die versionierten
Assets (`?v=…`) bleiben unberührt, Bilder-Caches auch.

## Belege

- `AlltagErinnerungRegelTest.frischeAdresseHaengtDieVersionAn` (neu) prüft
  beide Fälle (mit/ohne vorhandenen Query).
- App 0.8-frischladen; Gradle-Bau (Unit-Tests + APK) als Beleg; Installation
  und Live-Test am Gerät.

## Offen

- Live-Nachweis: Nach Installation zeigt die App den (nun erreichbaren)
  Bericht-Knopf und der PDF-Export läuft.
