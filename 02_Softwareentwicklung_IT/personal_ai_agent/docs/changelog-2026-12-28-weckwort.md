# Weckwort „Hey Orbi“ und „Hey Agent“ (28.12.2026, Issue #11)

Die Android-App hört auf Wunsch selbst auf „Hey Orbi“ und „Hey Agent“. Termux und Backend müssen dafür nicht laufen.

**Ablauf**

1. `WeckwortDienst` (Vordergrunddienst mit Dauermeldung) prüft den Ton des Mikrofons auf dem Gerät.
2. Nach einem Treffer kommt ein kurzer Ton. Die App geht auf, ein ruhendes Backend wird angestoßen.
3. Gleichzeitig nimmt `WeckwortFrage` auf, was direkt danach gesagt wird (Ende nach 1,2 s Stille, höchstens 20 s) und
   kürzt lange Pausen.
4. Steht die Seite, beginnt `weckwort.js` das Gespräch und schickt die Aufnahme als erste Frage, dann ohne Begrüßung.
   Ohne Frage begrüßt Orbi wie gewohnt.

**Andere Apps haben beim Mikrofon Vorrang (Issue #768).** Der Dienst hielt das Mikrofon dauernd offen, andere Apps
nahmen danach nicht mehr zuverlässig auf. Jetzt lässt er es los, sobald eine andere App aufnimmt oder ein Telefonat
läuft, und hört drei Sekunden nach dem Ende von selbst weiter zu. App-Version 0.14-mikrofon.

**Kein erzwungener Telefonmodus mehr (Issue #763).** Zuerst öffnete das Weckwort immer das Telefonbild, das den Chat
verdeckt. Jetzt gilt der Auto-Schalter: Ist er aus, läuft ein normales Gespräch, der Chat bleibt sichtbar und bedienbar.

**Datenschutz**

- Standard ist **aus**. Der Schalter steht im Checks-Fenster und nur in der Android-App.
- Vor dem Weckwort verlässt kein Ton das Gerät. Aufnahmen liegen nur im Arbeitsspeicher und verfallen, wenn sie
  niemand abholt. Die Frage geht danach denselben Weg wie jedes Gespräch mit Orbi.
- Während eines Gesprächs oder einer Aufnahme gibt der Dienst das Mikrofon frei.

**Bibliotheks-Check:** sherpa-onnx 2.0.4 (Apache-2.0) mit dem Modell `kws-zipformer-gigaspeech-3.3M` (Apache-2.0). Gründe:
Weckwörter stehen als Text in `WeckwortRegel`, ein Training entfällt. Der September-Beschluss openWakeWord hätte ein
eigenes Training gebraucht. Gradle lädt beide Dateien aus den Releases und prüft ihre SHA-256-Summen; im Repo liegen
sie nicht.

**Messung am Gerät mit künstlichen Stimmen**

Windows-Sprachausgabe, eine deutsche und zwei englische Stimmen, drei Tempi. „Mit Rauschen“ heißt: leiser und mit
künstlichem tiefem Rauschen. Das Modell versteht die deutsche Aussprache anders: „Hey Orbi“ kommt als `HEY ALL BE` an,
„Hey Agent“ als `HEY AGAIN`. Diese Silben sind deshalb eingetragen.

| Einstellung (Anhebung, Schwelle) | erkannt, sauber | erkannt, mit Rauschen | Fehlalarme in 32 anderen Sätzen |
|---|---|---|---|
| 1,5 / 0,25 | 10 von 16 | 10 von 16 | 0 |
| 2,0 / 0,15 | 16 von 16 | 12 von 16 | 0 |
| **2,0 / 0,10, dazu die Schreibweisen mit HENRY und HE** | **16 von 16** | **15 von 16** | **0** |
| 3,0 / 0,10 | 14 von 16 | 11 von 16 | 0 |

Die 32 Sätze enthalten zwölf ähnlich klingende („Hey, alles klar bei dir?“, „Hey Obi, hast du Schrauben?“). Dazu kamen
10,5 Minuten vorgelesener Fließtext mit der gewählten Einstellung, ohne Fehlalarm. Die Schreibweisen wurden an denselben
künstlichen Aufnahmen ausgesucht; mit anderen Stimmen kann die Quote niedriger liegen.

**Grenzen**

- Eine echte Stimme, das Auto und der Akkuverbrauch sind noch nicht gemessen.
- Läuft das Backend nicht, wartet die Antwort auf dessen Start (früher 8 bis 10 s gemessen).
- Aus dem Hintergrund kommt die App nur mit der Android-Erlaubnis „Über anderen Apps einblenden“ nach vorn. Sonst
  erscheint eine Meldung zum Antippen. Bei gesperrtem Handy bleibt die Sperre bestehen.
- Nach einem Neustart des Handys hört der Dienst erst wieder zu, wenn die App einmal geöffnet wurde. Android erlaubt
  einen Mikrofondienst nicht aus dem Hintergrund.
- Android Auto ist nicht angebunden.
