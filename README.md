# Ratsradar Dresden

**English summary.** Ratsradar analyses 3.943 council papers (Vorlagen and Anträge, 2024 to 2026) of the City of Dresden from the open OParl interface. Deliberation metrics come from structured fields without a language model; a topic label "mobility" comes from one structured `claude -p` call per paper (one retry on error), checked on a held-out test set of 70 papers against reference labels from a second model. Finding: mobility papers move faster through Dresden's council bodies, median 20 days from the paper date to the last deliberation with a result other than adjournment, versus 30 days for all other papers (data as of 2026-12-05).

## Befund

**Vorlagen zur Mobilität laufen schneller durch die Dresdner Ratsgremien.** Gemessen wird nicht bis zum Beschluss im Stadtrat, sondern bis zur letzten Beratung mit Ergebnis in irgendeinem Gremium, auch in Ausschüssen und Ortschaftsräten. Vom Vorlagendatum bis zur letzten Beratung mit einem Ergebnis außer Vertagung vergehen im Median 20 Tage (n = 369), bei allen übrigen Vorlagen 30 Tage (n = 3.463). Zeitraum 2024 bis 2026, Datenstand 2026-12-05.

Der Abstand bleibt innerhalb der Vorlagentypen bestehen, außer bei Vergaben:

| Gruppe | Mobilität, Median Tage | übrige, Median Tage |
|---|---|---|
| sonstige Vorlage | 26 | 33 |
| Antrag | 41 | 69 |
| Vergabe (VOB/VOL) | 14 | 15 |

**Gegenprobe.** Der Abstand der Mediane beträgt 10 Tage, das 95-%-Bootstrap-Intervall reicht von 6 bis 13 Tage (10.000 Ziehungen, Startwert 20261204, Mobilität und übrige getrennt gezogen; nachrechenbar aus [export/vorlagen.csv](export/vorlagen.csv), Verfahren in [ratsradar/export.py](ratsradar/export.py)). Ohne Sprachmodell, nur mit dem Titel-Muster als Klasse, bleibt die Richtung, der Abstand schrumpft aber deutlich: 25 Tage (n = 236) gegen 29 Tage (n = 3.596). Diese Rechnung braucht die Titel und läuft deshalb nur auf der lokalen SQLite.

**Typmix.** Unter den Mobilitätsvorlagen mit Durchlaufzeit sind Vergaben fast doppelt so häufig wie unter den übrigen (87 von 369 gegen 421 von 3.463), und Vergaben laufen schnell. Ein Teil der 10 Tage kann deshalb auf die Zusammensetzung zurückgehen. Je Vorlagengruppe getrennt gerechnet, mit gleichem Verfahren und Startwert:

| Gruppe | n Mobilität / übrige | Abstand der Mediane, Tage | 95-%-Intervall, Tage |
|---|---|---|---|
| sonstige Vorlage | 229 / 2.876 | 7 | 5 bis 12 |
| Antrag | 53 / 166 | 28 | 4 bis 52 |
| Vergabe (VOB/VOL) | 87 / 421 | 1 | 0 bis 1 |

Bei Vergaben nimmt der Abstand in den Ziehungen nur die Werte 0 und 1 an (ganze Tage, viele gleiche Werte); dort gibt es keinen nennenswerten Unterschied. Gewichtet mit der Zahl der Mobilitätsvorlagen je Gruppe bleibt ein Abstand von 8,6 Tagen, Intervall 5,1 bis 12,7 Tage. Diese Gewichtung ist die für den Abstand günstigste: Gewichtet mit der Zahl der übrigen Vorlagen sind es 7,3 Tage (5,4 bis 11,3), mit allen Vorlagen 7,4 Tage (5,5 bis 11,3). Im Punktwert ist der Abstand bereinigt um den Typmix also etwas kleiner, das Intervall schließt 0 in allen drei Gewichtungen aus. Die Werte stehen in [export/kennzahlen.json](export/kennzahlen.json) unter `bootstrap_je_gruppe`, `bootstrap_typmix_bereinigt` und `bootstrap_typmix_andere_gewichte`.

**Klassifikationsfehler.** Das Intervall von 6 bis 13 Tagen erfasst nur die Streuung der Durchlaufzeiten, nicht Fehler der Klassifikation. Rechnet man diese ein, wird es breiter: Je Ziehung werden die Labels anhand der Testmessung neu gewürfelt, getrennt nach den beiden Schichten der Testmenge (Titel-Muster trifft oder nicht), dann folgt dieselbe Bootstrap-Ziehung. Mit Jeffreys-Prior liegt die Mitte bei 9 Tagen, das 95-%-Simulationsintervall bei 3 bis 12 Tagen; mit gleichverteiltem Prior bei 8 Tagen, 2 bis 11 Tage. Die Rechnung nimmt an, dass Fehler nicht von der Durchlaufzeit abhängen (gegeben Schicht und Label); unter dieser Annahme verkleinert Fehlklassifikation den Abstand, und das Intervall schließt 0 in beiden Fällen aus. Die Verschiebung der Mitte stammt aus dem Prior, denn in der Schicht ohne Titel-Muster zeigt die Testmessung keinen Fehler. Die Breite hängt vor allem an dieser Schicht: Dort stützen nur 2 Testfälle mit Label Mobilität die 180 Mobilitätslabels mit Durchlaufzeit und 33 Testfälle ohne Mobilität die 3.416 übrigen Labels. Für Vorlagen ohne lesbaren Text nimmt die Rechnung dieselben Fehlerraten an, obwohl im Test nur 1 solche Vorlage war. Die Referenz der Testmessung ist ein zweites Modell (Opus 5.5), kein Mensch; Fehler, die beide Modelle gleich machen, erfasst diese Rechnung nicht. Weil die Schicht am Titel hängt, läuft sie nur auf der lokalen SQLite. Werte in [export/kennzahlen.json](export/kennzahlen.json) unter `bootstrap_mit_fehlklassifikation`.

Der Befund beschreibt, er erklärt nicht. Ob Mobilitätsvorlagen schlichter sind, anders eingebracht werden oder politisch weniger strittig sind, zeigen diese Daten nicht.

Von 3.943 Vorlagen im Umfang betreffen 380 die Mobilität (9,6 %). Zum Umfang zählen Vorlagen, EILT-Vorlagen und Anträge; 686 Vorlagen anderer Typen im selben Zeitraum (Petitionen, Anfragen, Vorschlagsrecht der Stadtbezirksbeiräte, Infovorlagen) bleiben außen vor, gezählt in [export/kennzahlen.json](export/kennzahlen.json) unter `ausgeschlossene_vorlagentypen`.

## Messung der Themenklasse

Gemessen am zurückgehaltenen Test-Satz (n = 70, davon 30 Mobilität laut Referenz), nach einer Entwicklungsrunde an 30 getrennten Vorlagen. Systemtext danach eingefroren (Fassung `d74ebcd15c0b`).

| Verfahren | Precision (95 % Wilson) | Recall (95 % Wilson) |
|---|---|---|
| Sprachmodell (`claude-sonnet-5-5`, ein Aufruf je Vorlage, bei Fehler ein zweiter) | 1,00 (0,88 bis 1,00) | 0,97 (0,83 bis 0,99) |
| Titel-Muster ohne Sprachmodell (zehn Wortstämme) | 0,80 (0,64 bis 0,90) | 0,93 (0,79 bis 0,98) |

**Der Vergleich begünstigt das Titel-Muster.** Die Hälfte der Stichprobe wurde nach genau diesem Muster gezogen; in dieser Schicht trifft es seine Kandidaten per Konstruktion. Aussagekräftig ist die Zufallsschicht (n = 35, davon 2 Mobilität laut Referenz): Dort findet das Titel-Muster 0 von 2 Mobilitätsvorlagen, das Sprachmodell 2 von 2. Zwei Fälle reichen für keinen belastbaren Recall, zeigen aber, dass der Recall von 0,93 für das Muster nicht für Vorlagen ohne passenden Titel gilt.

**Referenz:** Die Referenz-Labels stammen von Claude Opus 5.5 (Effort high) nach dem Codebuch ([codebuch.md](codebuch.md)) und aus demselben Material, mit dem Systemtext Fassung 1. Das sind keine menschlichen Labels. Der Systemtext der Klassifikation wurde danach an den 30 Entwicklungs-Vorlagen einmal auf die Referenz hin abgestimmt (Fassung 2: ein Hinweis, dass Vergaben, Förderungen, Widersprüche und Konzepte mit Verkehrsgegenstand zur Mobilität zählen) und erst dann am Test-Satz gemessen. Precision und Recall sind ungewichtet über die geschichtete Stichprobe gerechnet und damit nicht auf alle Vorlagen hochrechenbar. Die Zahlen sind deshalb eine Übereinstimmung zweier Modelle derselben Familie, keine Trefferquote gegen menschliches Urteil. Die Veröffentlichungsschwelle (Precision und Recall je mindestens 0,85 als Punktwert) steht seit dem ersten Commit (2026-12-04) im Code, also vor der Messung am Test-Satz (2026-12-05), und ist für diese Übereinstimmung erreicht.

## Aufbau

```mermaid
flowchart LR
  A[OParl Dresden<br/>papers, meetings, agendaitems] --> B[(SQLite)]
  B --> C[Kennzahlen<br/>ohne Sprachmodell]
  B --> D[PDF laden<br/>Text lokal ziehen]
  D --> E[claude -p<br/>JSON-Schema]
  E --> B
  F[Stichprobe 100<br/>30 Entwicklung, 70 Test] --> G[Messung]
  E --> G
  C --> H[export/vorlagen.csv<br/>export/kennzahlen.json]
  G --> I[export/messung.json]
```

Kennzahlen je Vorlage: Durchlaufzeit vom Vorlagendatum bis zur letzten Beratung mit Ergebnis (Vertagungen zählen nicht als Ende), Zahl der Gremien, Vertagungen, Ergebnis. Die 70 vorkommenden Ergebniswerte der Schnittstelle sind in [ratsradar/kennzahlen.py](ratsradar/kennzahlen.py) vier Klassen zugeordnet.

## Grenzen

- **Referenz von einem Modell.** Siehe oben. Zwei Modelle einer Familie können dieselben Fehler teilen.
- **Geschichtete Stichprobe.** 50 Vorlagen wurden nach Titel-Muster gezogen, 50 zufällig aus den Vorlagen ohne Muster-Treffer. Von den 30 Mobilitätsvorlagen im Test-Satz kommen nur 2 aus der Zufallsschicht. Der Recall bei Vorlagen ohne passenden Titel ruht damit auf sehr wenigen Fällen.
- **Volltext.** Die meisten Vorlagen haben kein Hauptdokument; dann wird die erste PDF-Anlage gelesen, die nicht immer die Vorlage selbst ist. Ans Modell gehen höchstens die ersten 12.000 Zeichen des gezogenen PDF-Textes (Leerraum zusammengefasst), dazu Titel und Vorlagentyp; wie viele Texte dabei gekürzt wurden, ist nicht gezählt. Ohne lesbaren Text entscheidet das Modell aus Titel und Vorlagentyp (5,6 % der Vorlagen).
- **Ende der Durchlaufzeit.** Als Ende zählt die letzte Beratung mit einem Ergebnis außer Vertagung, also auch eine Verweisung oder eine Zustimmung im vorberatenden Ausschuss. Vorlagen, die zum Datenstand noch laufen, enden damit vorläufig an ihrer bisher letzten Beratung; ihre Durchlaufzeit fällt eher zu kurz aus.
- **Unplausible Vorlagendaten.** Bei 44 Vorlagen liegt mindestens eine Sitzung vor dem Vorlagendatum, fast alle sind Vorlagen von Ortschaftsräten. Für die 40 davon mit Ergebnis wird keine Durchlaufzeit gerechnet, die übrigen sind ohnehin offen. Ergebnis und Gremien zählen weiter. Wie oft das Datum zu spät liegt, ohne dass eine Sitzung davor liegt, lässt sich aus den Daten nicht erkennen.
- **Schnelligkeit ist nicht Qualität.** Die Durchlaufzeit misst den Weg durch die Gremien, nicht die Umsetzung.
- **Modell-Läufe über Claude Code.** Die Klassifikation lief als `claude -p` über ein Claude-Team-Konto, nicht über einen eigenen API-Schlüssel. Nachstellen mit eigenem Zugang: Claude Code installieren und anmelden, dann die Befehle unten. Der genaue Aufruf steht in [ratsradar/klassifikation.py](ratsradar/klassifikation.py).

## Laufzeit, Token, Kosten

3.943 klassifizierte Vorlagen (Exportschlüssel `modell.aufrufe` zählt Vorlagen, nicht Aufrufe), im Endstand bei keiner ein Fehler. Je Lauf gibt es höchstens zwei Versuche; ein angehaltener Lauf wiederholt beim Neustart die gescheiterten Vorlagen und überschreibt deren Zeile, Wiederholungen werden nicht gezählt. Zeit, Token und Kosten stammen aus der zuletzt gespeicherten Zeile je Vorlage, ohne überschriebene Wiederholungen, ohne die Läufe mit Systemtext Fassung 1 und ohne Referenz-Labels; die Summen sind deshalb eine Untergrenze. Je Vorlage im Mittel 2,33 Sekunden Modellzeit, 4.372 Eingabe-Token und rechnerisch 0,0103 USD, zusammen 40,72 USD. Der Kostenwert ist der rechnerische Wert `total_cost_usd`, den Claude Code je Aufruf ausgibt; die Läufe liefen über ein Team-Abo, nicht über Abrechnung je Token.

## Nachstellen

Gelaufen und getestet nur unter Windows mit Python 3.14; verlangt wird Python 3.12 oder neuer. Unter Linux oder macOS heißt der Installationsbefehl `.venv/bin/pip`, der Baumabbruch bei Zeitüberschreitung ist dort ungetestet.

```
python -m venv .venv
.venv\Scripts\pip install pypdf pytest
python -m ratsradar.abruf papers      # ebenso meetings, agendaitems
python -m ratsradar.zaehlung
python -m ratsradar.stichprobe
python -m ratsradar.referenz          # Referenz-Labels
python -m ratsradar.lauf entwicklung
python -m ratsradar.lauf test
python -m ratsradar.messung test
python -m ratsradar.lauf alle
python -m ratsradar.export 2026-12-05
python -m pytest
```

## Daten

Quelle: OParl-Schnittstelle der Landeshauptstadt Dresden, `https://oparl.dresden.de`. Lizenzfeld der Schnittstelle: `https://www.govdata.de/dl-de/zero-2-0`. Abgerufen am 04. und 05.12.2026, Datenstand 2026-12-05. Die Endpunkte für Personen und Mitgliedschaften wurden nicht abgerufen.

Das Repository enthält keine Titel, keine PDF-Texte, keine PDFs und keine Namen. [export/vorlagen.csv](export/vorlagen.csv) enthält je Vorlage nur OParl-Kennung, Datum, Vorlagentyp als Oberbegriff (ohne Antragsteller, Stadtbezirk oder Ortschaft, also etwa „Antrag“ statt des Fraktionsnamens), Themenklasse und Kennzahlen; daraus lassen sich die Mediane der Durchlaufzeit, auch je Vorlagengruppe, und das Bootstrap-Intervall nachrechnen. Messwerte, Laufzeit, Token und Kosten stehen in [export/messung.json](export/messung.json) und [export/kennzahlen.json](export/kennzahlen.json); die Gegenrechnung mit dem Titel-Muster braucht die lokale SQLite.

Der Code steht unter der MIT-Lizenz ([LICENSE](LICENSE)). Für die Daten gilt das Lizenzfeld der Schnittstelle oben.
