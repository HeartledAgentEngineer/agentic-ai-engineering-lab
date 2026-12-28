# Erinnerungen aufräumen und klein halten (28.12.2026, Issue #652)

Im Blatt „Erinnerungen“ gibt es zwei neue Knöpfe: **Aufräumen vorschlagen** und **Papierkorb**.

**Vorschlag, ändert nichts**

- Doppelte Einträge und Termine, die mehr als 30 Tage vorbei sind, findet der Dienst selbst.
- Belangloses beurteilt das Sprachmodell des Agenten mit Speicherausschluss, je 40 Einträge ein Aufruf.
- Einträge ab Wichtigkeit 4 schlägt er nie vor. „Merk dir …“ speichert ab jetzt mit Stufe 4.
- Ist das Modell nicht erreichbar, nennt die App die Zahl der unbeurteilten Einträge.

**Papierkorb**

- Bewegt wird nur, was angehakt ist. Orbi benutzt es dann nicht mehr, es bleibt aber samt Vektor und Verlauf erhalten.
- Zurückholen stellt den Eintrag unverändert wieder her.
- Aussortiertes lernt der Agent aus Gesprächen nicht von selbst wieder.
- Auch das ältere Aufräumen von Wiederholungen verschiebt jetzt in den Papierkorb. „Entfernen“ an einem einzelnen
  Eintrag löscht weiter endgültig.

**Strengere Aufnahme:** Neue Erinnerungen müssen auch in einem halben Jahr noch gelten, dazu kommen feste Termine.
Tagesereignisse, Testfragen und die Bedienung des Assistenten bleiben draußen. Sie stehen im Gesprächsarchiv.

**JSON oder SQLite:** Der Speicher bleibt eine JSON-Datei. Bei einigen hundert Einträgen liegt er komplett im
Arbeitsspeicher und wird bei jeder Änderung vollständig und sicher ersetzt. Ein Umzug brächte hier keinen Gewinn.

**Rückweg:** Ältere Fassungen kennen das Feld `papierkorb` nicht und zeigen Aussortiertes wieder normal an.

**Bibliotheks-Check:** Eigene Fachlogik auf dem vorhandenen Speicher, keine neue Abhängigkeit.
