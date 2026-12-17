# Agentic AI Engineering Lab

Hier entwickle ich KI-Anwendungen und Werkzeuge für den Alltag. Im Lab liegen auch Prototypen und Zwischenstände.

## Was möchtest du ausprobieren?

**[Zum öffentlichen Portfolio mit Projekten und Demos →](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering)**

Die Links führen direkt zur jeweiligen Projektseite im öffentlichen Portfolio. Dort findest du Beispiele und Hinweise zum Ausprobieren.

| Ich möchte … | Projekt |
| --- | --- |
| Text diktieren, statt ihn zu tippen | [typeFREE](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/tools/typefree) |
| Markierten Text vorlesen lassen | [readFREE](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/tools/readfree) |
| Text aus einem Screenshot hören | [ShotReader](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/tools/shotreader) |
| Die drei Sprachwerkzeuge mit Microsoft Foundry kennenlernen | [Foundry-Demos](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/tools/foundry-demos) |
| Den Aufbau eines persönlichen KI-Assistenten verstehen | [Personal AI Agent](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/projects/personal-ai-agent) |
| Konzerte finden und Playlists aus Setlists erstellen | [Concertify](https://github.com/HeartledAgentEngineer/agentic-ai-software-engineering/tree/main/projects/concertify) |

## In der Entwicklungswerkstatt

[Softwareentwicklung](02_Softwareentwicklung_IT/) · [Azure-Projekte](03_Azure_Projects/) · [IT und industrielle Automatisierung](01_IT-OT_Integration/)

Eine Aufgabe beginnt als Issue. Auf einem eigenen Branch erarbeite ich mit KI-Agenten eine Lösung, teste sie lokal und lasse sie unabhängig prüfen. Im Pull Request lässt sich nachvollziehen, was sich ändert und welche Prüfungen stattgefunden haben.

Jeder Pull Request durchläuft elf Pflichtprüfungen in GitHub Actions, darunter eine Datenschutz-Schranke gegen persönliche Daten. Erst wenn alle grün sind, kann er nach `main`. Für die Übernahme ins öffentliche Portfolio gibt es eine eigene Freigabe. Dependabot prüft jeden Montag die GitHub-Actions-Workflows und die Python-Pakete von Concertify und Personal AI Agent und schlägt Updates als Pull Request vor. Auch diese Vorschläge müssen alle Pflichtprüfungen bestehen und werden von Hand gemergt.

[Mehr zur Arbeit mit KI-Agenten](docs/agentic-engineering-methode.md)
