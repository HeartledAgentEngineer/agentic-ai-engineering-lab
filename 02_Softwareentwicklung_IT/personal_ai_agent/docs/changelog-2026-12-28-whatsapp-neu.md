# Neue WhatsApp-Nachrichten mitlesen (28.12.2026, Issue #519)

Orbi kann auf Nachfrage sagen, was gerade auf WhatsApp angekommen ist. Ältere Nachrichten stehen weiter im Archiv.

**Ablauf**

1. `MeldungenDienst` in der Android-App bekommt eingehende Benachrichtigungen und beachtet nur WhatsApp.
2. `MeldungenBestand` hält höchstens 200 Nachrichten und höchstens 12 Stunden lang.
3. Nach jeder neuen Nachricht und bei jeder Rückkehr in die App geht der ganze kurze Bestand an
   `POST /api/handy/meldungen` auf demselben Gerät. Schläft das Backend, kommt er beim nächsten Mal vollständig an.
4. Das Werkzeug `whatsapp_neu` liest ihn im Chat und im Sprachgespräch, auf Wunsch nur für eine Person oder Gruppe.

**Datenschutz**

- Standard ist **aus**. Nötig sind der Schalter im Checks-Fenster und der Benachrichtigungszugriff in Android.
- Android erteilt diesen Zugriff nur für alle Apps zusammen. Andere Apps verwirft der Dienst sofort.
- Texte liegen in App und Backend nur im Arbeitsspeicher und stehen nie im Log. Über HTTP sind sie nicht abrufbar.
- Ausschalten oder ein entzogener Zugriff leert den Bestand in der App sofort und im Backend, sobald es erreichbar ist.
- Fragt der Nutzer danach, gehen die passenden Nachrichten an das Sprachmodell, und Orbis Antwort steht im Chatverlauf.

**Grenzen**

- Stumme Chats, am PC gelesene Nachrichten und eigene Antworten fehlen. Bilder kommen nur als Hinweistext.
- Beendet Android die App, ist ihr Bestand weg. Offene Benachrichtigungen liest sie beim Neustart wieder ein.
- Am Gerät mit echten Nachrichten noch nicht belegt.

**Bibliotheks-Check:** `NotificationListenerService` und `NotificationCompat.MessagingStyle` gehören zu Android und
AndroidX. Eine zusätzliche Bibliothek ist nicht nötig.
