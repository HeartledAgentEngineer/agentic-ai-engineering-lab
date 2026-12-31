# Mikrofonverlust im Orbi-Gespräch (#946)

Endet die Mikrofonspur im laufenden Gespräch, versucht Orbi einmal pro Gespräch, den Eingang über die bestehende Standardauswahl neu zu verbinden. Voraussetzung sind eine bestätigte Mikrofonberechtigung und ein nicht stummgeschaltetes Gespräch. Die Sprachsitzung bleibt bei Erfolg bestehen. Eine vorübergehende Stille löst keine Neuverbindung aus.

Fehlt die Berechtigungsauskunft, scheitert der Versuch oder endet die Ersatzspur, beendet Orbi das Gespräch mit einem Hinweis. Auflegen und Stummschalten verhindern, dass verspätet eintreffende Spuren angeschlossen werden.

Synthetische Tests in frontend/tests/test_mikrofonspur.js. Geräteprobe mit Bluetooth steht aus.
