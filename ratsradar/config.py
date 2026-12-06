"""Feste Werte des Projekts. Aenderungen hier sind Entscheidungen, keine Stellschrauben."""
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent

# Modell fuer die Themenklasse, Aufruf ueber `claude -p` (Team-Konto, kein API-Schluessel)
MODELL = "claude-sonnet-5-5"

# Veroeffentlichungsschwelle fuer Precision und Recall (Punktwert am Test-Satz)
SCHWELLE = 0.85

# Unterthemen der Klasse Mobilitaet; Definitionen in codebuch.md
UNTERTHEMEN = (
    "radverkehr",
    "fussverkehr",
    "oepnv",
    "strasse_kfz",
    "parken",
    "verkehrssicherheit",
    "sonstige_mobilitaet",
)

# Hoechstens so viele Zeichen PDF-Text gehen ans Modell
MAX_ZEICHEN = 12000

# Einzige erlaubte Datenquelle
OPARL_HOST = "oparl.dresden.de"
OPARL_START = "https://oparl.dresden.de/bodies"

# Zeitraum der Auswertung nach Vorlagendatum (Gabriel, Freigabepunkt 1, 05.12.2026)
ZEITRAUM_VON = "2024-01-01"
ZEITRAUM_BIS = "2026-12-31"

# Zufallsstartwert der Stichprobe
STARTWERT = 20261204

# Ziehungen des Bootstrap-Intervalls fuer den Abstand der Mediane (Startwert STARTWERT)
BOOTSTRAP_ZIEHUNGEN = 10000

DATEN = WURZEL / "daten"
ROH = WURZEL / "roh"
PDF = WURZEL / "pdf"
LABELS = WURZEL / "labels"
EXPORT = WURZEL / "export"

# Referenz-Labels der Messung: von Opus 5.5, nicht von Hand (Gabriel, 05.12.2026)
LABEL_DATEI = LABELS / "stichprobe_opus.csv"
LABEL_QUELLE = "claude-opus-5-5, Effort high, nach codebuch.md (kein Mensch)"
DB_PFAD = DATEN / "ratsradar.sqlite"
