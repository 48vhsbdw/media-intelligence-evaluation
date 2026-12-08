# Evaluation von Media Intelligence

Der Standardlauf untersucht die gemeinsame Auswertung synthetischer Medieninformationen durch drei Organisationen. A und B berechnen unabhängig den SHA-256-Wert derselben synthetischen Bytefolge. A veröffentlicht auch einen Dateinamenshinweis und den zugehörigen Fall. B veröffentlicht seine Beobachtung und die Medienreferenz, führt den eigenen Fall aber privat. C dient als auswertende Stelle. Ein Dateiname und die Einordnung als Bild sind synthetische Angaben.

## Fall und Bewertung

[three_agencies.json](three_agencies.json) definiert die Eingaben, Freigaben, Abrufreihenfolge und erwarteten Antworten. Jede Organisation erhält einen eigenen API-Prozess und eine eigene PostgreSQL-Datenbank. C abonniert beide Quellen. Der Lauf löst jeden Abruf am regulären HTTP-Endpunkt aus.

1. Vor dem Austausch ist Cs Bestand leer.
2. Nach dem Abruf bei A soll C die Beobachtung über ihre Medienreferenz mit Dateiname und Fall A-17 verbinden können. Ein organisationsübergreifender Treffer steht noch aus.
3. Nach dem Abruf bei B soll C beide Beobachtungen über denselben SHA-256-Wert korrelieren. Der Treffer führt auf der Seite von A weiterhin zum Fall A-17. Bs privater Fall und die zugehörige Relation dürfen in Cs Bestand nicht erscheinen.

Für jede Phase wertet der Test die Objektliste und die Korrelationsantwort von C aus. Dabei werden die Herkunft der Hashbeobachtungen, Dateinamenshinweise und Fälle je Hashbeobachtung, sichtbare Fälle, Trefferpaare, Fallpfade des Treffers sowie die Sichtbarkeit der privaten Objekte mit den vorgegebenen Erwartungen verglichen.

## Ausführen

Die Referenzimplementierung wird neben diesem Verzeichnis unter `../media-intelligence` auf Commit `9cf77b253f0bfa251db7ea087dd0001d744662f8` erwartet. 

Für den Gesamtlauf mit allen Tests und dem Drei-Behörden-Fall:

```sh
docker compose run --build --rm evaluation python run.py full
docker compose down
```

Der Lauf erzeugt unter `results/` einen neuen Ordner. `scenario.json` enthält die fachlichen Soll- und Ist-Antworten, ihre Einzelbewertungen und die zugrunde liegenden API-Daten. `pytest.txt`, `tests.xml` und `environment.json` dokumentieren technische Fehler, Teststatus, Referenzstand, Softwareversionen und Prüfsummen. Eine fehlgeschlagene Bewertung führt zu einem Fehlerstatus. Ein während der Ausführung abgebrochener Fall erhält keinen erfolgreichen Fachbefund.

Bei lokal installierten Testabhängigkeiten und erreichbarem PostgreSQL kann der Lauf mit `python run.py scenario` und gesetzter `EVALUATION_DATABASE_URL` gestartet werden. Der Datenbankbenutzer muss temporäre Datenbanken anlegen dürfen. Die drei lokalen API-Ports 18201 bis 18203 müssen frei sein.

Die ergänzenden Modell- und Integrationstests sind in der [Prüfmatrix](PRUEFMATRIX.md) dokumentiert. `python run.py full` führt diese Tests und den neuen Fall aus.
