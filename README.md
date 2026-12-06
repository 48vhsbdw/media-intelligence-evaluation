# Evaluation von Media Intelligence

Die Tests prüfen die Kriterien K1–K9 aus Kapitel 4 mit synthetischen Daten. Die [Prüfmatrix](PRUEFMATRIX.md) nennt für jeden Test die Eingaben und das erwartete Ergebnis.

- Die Modelltests legen Beobachtungen zu denselben und zu veränderten Dateien an. Sie prüfen, welche Treffer entstehen und zu welchen Fällen sie führen.
- Die Schematests prüfen Beispielpakete gegen das veröffentlichte JSON-Schema und eine Erweiterung. Der Paketleser erhält gültige und fehlerhafte Antworten.
- Für den Austausch laufen zwei Instanzen mit eigenen PostgreSQL-Datenbanken. Eine Instanz ruft die freigegebenen Daten der anderen über HTTP ab. Die Tests prüfen unter anderem, ob private Fälle verborgen bleiben, ob ein zweiter Abruf Duplikate erzeugt und ob eine korrigierte Fallzuordnung nach einem Neustart erhalten bleibt.

## Ausführen

Docker mit Compose wird benötigt. Die Referenzimplementierung muss unter `../media-intelligence` auf Commit `9cf77b253f0bfa251db7ea087dd0001d744662f8` liegen. Die Befehle im Evaluationsverzeichnis ausführen.

```sh
docker compose up --build --abort-on-container-exit --exit-code-from evaluation
docker compose down
```

Jeder Lauf schreibt einen neuen Ordner unter `results/`. In `pytest.txt` steht, welche Tests bestanden oder fehlgeschlagen sind. `environment.json` enthält die verwendeten Softwareversionen.
