# DeepSeek V4.1 Flash 1214 als Standardmodell (28.12.2026, Issue #702)

Die eingetragene Kennung `deepseek/deepseek-v4.1-flash` steht bei OpenRouter für die Fassung vom 10.09.2026.
Neue Fassungen haben ein eigenes Datum in der Kennung. Chat und Orbi nutzen jetzt
`deepseek/deepseek-v4.1-flash-1214`.

| Modell | Intelligence Index* | ZDR-Angebote | Median Eingabe/Ausgabe je 1 Mio. Token | Probe | Kosten der Probe |
|---|---|---|---|---|---|
| V4.1 Flash (10.09.) | kein Wert | 27 | 0,21 / 0,78 $ | 10/10 | 0,00133 $ |
| V4.1 Flash 1017 | 31 | 47 | 0,15 / 0,60 $ | 10/10 | 0,00090 $ |
| **V4.1 Flash 1214** | 40 | 61 | 0,105 / 0,45 $ | 10/10 | 0,00052 $ |
| Mistral 5 Flash | 37 | 1 | 0,105 / 0,30 $ | 10/10 | 0,00062 $ |

\* Artificial Analysis, abgerufen über die Modellliste von OpenRouter am 28.12.2026.

**Probe:** fünf Aufgaben mit erfundenen Texten, je zweimal, ZDR erzwungen: Datum rechnen, JSON, Werkzeugaufruf,
Fundstellen, fehlende Angabe. Sie belegt die Grundfunktionen und ist keine Rangliste. Ein Testbild mit zwei Formen
beschrieben 1214 und die alte Fassung richtig. Bis zum ersten Text brauchte 1214 im Median 1,1 s, die alte Fassung
2,2 s (je vier kurze Antworten).

- Die Schnellauswahl behält drei Stufen. Die ältere Fassung und Mistral 5 Flash stehen unter „Alle Modelle“,
  sofern das OpenRouter-Konto sie freigibt.
- **Rückweg:** `LLM_MODEL=deepseek/deepseek-v4.1-flash` in der `.env`. Ein dort gesetzter Wert geht vor.
- Wer im Chat selbst ein Modell gewählt hat, behält es: Die Wahl liegt im Browser und geht dem Standard vor.
- Hermes am PC läuft mit 1214 (zwei Testläufe). Der Hermes-Auftrag am Handy (`HERMES_LOCAL_MODEL`) bleibt auf der
  alten Fassung, bis dort ein Lauf belegt ist (#703).
