# Orbi-Sprachchat und Navigation – Issue #329

Stand: Der beschriebene Code ist lokal mit synthetischen Daten geprüft. Unabhängige Ergebnisprüfung und native Handyabnahme stehen noch aus. Dieser Eintrag schließt das übergeordnete Orbi-Goal nicht ab.

## Verhalten

- Spracheingaben und abgeschlossene Antworten erscheinen als normale Chatblasen mit „🎙 Sprache“. Das vorhandene Verlaufsformat speichert die Kennzeichnung; sie wird beim erneuten Laden wieder angezeigt.
- Das Gespräch bindet sich beim Start an den bestehenden Haupt- oder Code-Chat. Die Bindung bleibt beim Wiederverbinden erhalten. Meldungen eines anderen Chats werden nicht in die gerade sichtbare Unterhaltung gemischt.
- Die sichtbare Statusanzeige hält einen Zustand ungefähr 600 ms. Der zuletzt angeforderte Zustand folgt danach; Pegelmeldungen verschieben den Wechsel nicht ständig. Audio und Unterbrechen reagieren weiterhin sofort. Auflegen beendet ausstehende Anzeigewechsel.
- Gleichlautende Spracheingaben nach einer abgebrochenen Antwort bleiben anhand ihrer unterschiedlichen Nachrichtenkennungen erhalten. Die bestehenden Regeln für andere Chatnachrichten bleiben bestehen.
- Der Telefonmodus bezeichnet das Sprachgespräch in der App, auch über eine Freisprechanlage. Lokale Oberflächenbefehle werden dort übersprungen; „weiter“ wird im Gesprächskontext an das Sprachmodell gegeben. Die Oberfläche springt dabei nicht in andere Ansichten.

## Erlaubte Navigation außerhalb des Telefonmodus

| Gesprochener Befehl | Ziel |
| --- | --- |
| „zeig mir den Alltag“ | Vorhandener Alltag-Reiter |
| „öffne die Fotos“ | Vorhandener Bereich Anlässe/Erzählen |
| „zurück zum Chat“ | Chat |
| „Schlaf von gestern“ | Alltag → Schlaf → Tag am vorherigen lokalen Kalendertag |

Die Navigation verwendet eine feste Liste erlaubter Ziele. Datumsnavigation erlaubt nur `normal` und `schlaf` sowie den Tagesversatz `0` oder `-1`. Unbekannte Werte werden vor dem Ansichtswechsel abgelehnt. Der neue Alltag-Einstieg ändert Ansichts- und Datumszustand und verwendet bestehende Lader. Im Browsernachweis erfolgten dabei ausschließlich GET-Abrufe, ohne neue Analyse oder Speichern.

## Technische Schnittstelle

`POST /api/voice/session/start` nimmt optional `conversation_id` entgegen. Verwendet werden die vorhandenen Chats `conv_main` und `conv_code`; unbekannte Kennungen werden auf den Hauptchat normalisiert. Der Sprachkanal übergibt die Bindung auch beim Wiederaufbau einer verlorenen Sitzung.

Neue `chat_message`-Ereignisse enthalten `message_id`, `role`, `content`, `conversation_id` und die Sprachkennzeichnung. Der Client übernimmt dieselbe Kennung nur einmal. Die vorhandenen Transkript-, Modellsatz- und Audioereignisse erzeugen keine zusätzlichen Chatkopien. Speicherung erfolgt über `chat_verlauf`, ohne zweites Archiv.

Geänderte Frontenddateien laden mit Cachekennung `20261210C`. Der Morgenkarten-Test prüft mindestens `20261207A`: fehlende oder alte Versionen scheitern, reguläre spätere Cachewechsel sind zulässig.

## Prüfbelege

- 28 gezielte Abnahmen: 14 Python- und 14 JavaScript-Tests, unveränderte eingefrorene Testdateien.
- Breitere Prüfung: 146 Sprach-/Verlaufsfälle und 93 Fälle des vorhandenen Frontend-Projektaufrufs, ohne Fehler oder übersprungene Tests.
- Der Quellstand blieb während der Prüfung unverändert.
- Browsercheck der echten Oberfläche mit synthetischen API- und Sprachkanalantworten: zwei Sprachblasen, keine doppelte Eingabe, Statuswechsel nach rund 602 ms, Schlafansicht am erwarteten Vortag, ausschließlich lesende Abrufe. Keine JavaScript-Fehler.

Die Tests verwenden erfundene Daten und temporäre Verzeichnisse. Der Browsercheck nutzt ein frisches Profil, blockierte externe Verbindungen und gesperrten Mikrofonzugriff. Er belegt weder reale Spracherkennung noch Bluetoothbetrieb oder native Handyfunktionen.

Aus `backend/` mit Projekt-Interpreter, `node` im Suchpfad und isoliertem Testbenutzer wurden folgende Prüfumfänge ausgeführt:

```text
python -m pytest tests/test_bargein_sprachfilter.py tests/test_chat_verlauf.py tests/test_chat_verlauf_service.py tests/test_chatverlauf_isoliert.py tests/test_orbi_sprachchat.py tests/test_orbi_sprachchat_korrekturen.py tests/test_orbi_sprachnavigation.py tests/test_sprachbefehle.py tests/test_sprache_endpunkt.py tests/test_spracheingabe.py tests/test_sprachfilter_toene_rauschen.py tests/test_voice_live_zuverlaessigkeit.py tests/test_voice_session.py tests/test_voice_wiederaufnahme.py -q --tb=short
python -m pytest tests/test_frontend_node.py -q --tb=short
```

## Noch offen im Gesamtgoal

Native Geräteabnahme, ein längeres echtes Sprachgespräch, Bluetooth und „Hey Orbi“ sowie die weitere OrbitDesk-Verknüpfung bleiben eigene Nachweise beziehungsweise Arbeitspakete. Dieser Patch nutzt die bestehende Auswahl von Sprach- und TTS-Modellen.
