"""Titel-Muster ohne Sprachmodell: Schichtung der Stichprobe und Vergleichswert zur Klassifikation."""

_UMSCHRIFT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def normiere(text: str) -> str:
    return " ".join(text.lower().translate(_UMSCHRIFT).split())


# Wortstaemme in normierter Schreibweise (klein, ae/oe/ue/ss), Treffer als Teilzeichenkette.
# Ausgangspunkt: Muster aus SchonGemacht SOURCE-oparl.md Zeile 67 (nur Radverkehr).
# Gewaehlt am 05.12.2026 nach Trefferzahlen im Zeitraum 2024 bis 2026 (werkzeug/stamm_treffer.py):
# zusammen 242 von 3.943 Titeln. "strasse" (582), "park" (102) und "bahn" (89) bewusst nicht,
# sie treffen vor allem Adressen, Parkanlagen und Bahnhofsumfeld.
TITEL_MUSTER: tuple[str, ...] = (
    "verkehr", "radweg", "fahrrad", "strassenbahn", "haltestelle",
    "oepnv", "mobilit", "gehweg", "strassenbau", "bruecke",
)


def ist_kandidat(titel: str) -> bool:
    t = normiere(titel or "")
    return any(m in t for m in TITEL_MUSTER)
