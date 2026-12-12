# Evaluation von Media Intelligence

Der Standardlauf betrachtet den Erkenntnisstand von A. Jede Organisation verwendet einen eigenen API-Prozess und eine eigene PostgreSQL-Datenbank. Die [Falldefinition](three_agencies.json) enthält die synthetischen Eingaben, die Abrufreihenfolge und die Sollantworten.

1. A erfasst drei unterschiedliche SHA-256-Werte für drei Medieninstanzen im eigenen Fall A-17. Vor dem Abruf enthält der lokale Bestand 13 Objekte einschließlich Relationen. Es entsteht kein Treffer.
2. A ruft B ab. Bs Hashbeobachtung stimmt mit der ersten lokalen Beobachtung überein. Bs Dateinamenshinweis `spur-07.jpg` und die Hosting-Referenz `https://b.invalid/07` beschreiben dieselbe Medieninstanz B1. Über B1 ist der freigegebene Fall B-24 erreichbar. B gibt außerdem die Medieninstanz B2 mit `spur-08.jpg`, `https://b.invalid/08` und einem eigenen Hashwert frei, der bei A keinen Treffer erzeugt. Erwartet werden 30 Objekte und ein Hashpaar.
3. A ruft C ab. C hat dieselbe Bytefolge unabhängig erfasst und gibt Hashbeobachtung und Medienreferenz frei. Cs Fall bleibt privat. C veröffentlicht die Serie C-S1 mit den Medien C1, C2 und C3 sowie die Serie C-S2 mit C3, C4 und C5. Über den Treffer bei C1 erreicht A unmittelbar nur die Serie C-S1 und damit zwei weitere Serienmedien mit eigenen Hashwerten. C-S2 ist erst über C3 erreichbar. Bei 53 sichtbaren Objekten erwartet A drei paarweise Treffer zwischen A1, B1 und C1. As übrige Hashbeobachtungen bleiben ohne Treffer.

Die Auswertung prüft pro Medieninstanz den Hashwert, die Dateinamen, Hosting-Referenzen sowie Fall- und Serienzuordnungen. Für jedes Trefferpaar prüft sie beide Endpunkte und die sichtbaren Kontextpfade. Die Bezeichnungen A1 bis C5 sind Kurzbezeichnungen für die Abbildungen und den Bericht. Alle Kontextbeziehungen werden aus den bei A sichtbaren API-Daten ermittelt.

## Ausführen

Die Referenzimplementierung wird neben diesem Verzeichnis unter `../media-intelligence` auf Commit `9cf77b253f0bfa251db7ea087dd0001d744662f8` erwartet. 

Für den Gesamtlauf mit allen Tests und dem Drei-Behörden-Szenario:

```sh
docker compose run --build --rm evaluation python run.py full
docker compose down
```

Der Lauf erzeugt unter `results/` einen neuen Ordner. `scenario.json` enthält die fachlichen Soll- und Ist-Antworten, ihre Einzelbewertungen und die zugrunde liegenden API-Daten. `comparison.json` enthält die Ergebnisse des Vergleichs mit STIX 2.1. `pytest.txt`, `tests.xml` und `environment.json` dokumentieren technische Fehler, Teststatus, Referenzstand, Softwareversionen und Prüfsummen. Eine fehlgeschlagene Bewertung führt zu einem Fehlerstatus. Ein während der Ausführung abgebrochenes Szenario erhält keinen erfolgreichen Fachbefund.

Bei lokal installierten Testabhängigkeiten und erreichbarem PostgreSQL kann der Lauf mit `python run.py scenario` und gesetzter `EVALUATION_DATABASE_URL` gestartet werden. Der Datenbankbenutzer muss temporäre Datenbanken anlegen dürfen. Die drei lokalen API-Ports 18201 bis 18203 müssen frei sein.

Die ergänzenden Modell- und Integrationstests sind in der [Prüfmatrix](PRUEFMATRIX.md) dokumentiert. Dort ist auch der Vergleich mit STIX 2.1 (C01 bis C09) beschrieben. `python run.py full` führt alle Tests und das Drei-Behörden-Szenario aus.
