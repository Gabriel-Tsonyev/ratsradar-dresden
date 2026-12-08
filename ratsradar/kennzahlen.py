"""Kennzahlen zum Beratungsweg je Vorlage, ohne Sprachmodell. Reine Funktionen."""
from datetime import date

# Alle Ergebniswerte der TOPs mit Vorlage aus dem Zaehlbericht vom 05.12.2026 (70 Werte).
# beschlossen = Sachentscheidung dafuer, abgelehnt = dagegen, vertagt = Beratung ohne Entscheidung
# verschoben, sonstig = alles andere (Kenntnisnahme, Verweisung, erledigt, Richtung unklar).
_BESCHLOSSEN = [
    "Zustimmung", "Zustimmung mit Änderung", "Zustimmung mit Ergänzung",
    "Zustimmung über Umlaufverfahren nach Fachförderrichtlinie", "gewählt", "punktweise Zustimmung",
    "Zustimmung - Petition nicht abgeholfen", "einstimmig", "Zustimmung - Petition teilweise abgeholfen",
    "Einigung", "Zustimmung - Petition abgeholfen", "punktweise Zustimmung mit Änderung",
    "punktweise Zustimmung mit Ergänzung", "Benennung", "Zustimmung mit Hebung",
    "Zustimmung mit Änderung sowie Hebung", "Zustimmung mit Verweisung",
]
_ABGELEHNT = [
    "Ablehnung", "Ablehnung mit Ergänzung", "punktweise Ablehnung", "Ablehnung mit Änderung",
    "Ablehnung des durch den Einreicher geänderten Antrages", "ablehnend zur Kenntnis genommen", "Ablehnung/Ersetzung",
]
_VERTAGT = [
    "Vertagung", "Vertagung nach 22 Uhr", "Vertagung durch Einreicher", "Vertagung auf Geschäftsordnungsantrag",
    "Vertagung nach 21 Uhr", "Vertagung - Entscheidung des Stadtrates zur betroffenen Vorlage/Antrag ausstehend",
    "Vertagung nach 19 Uhr", "Vertagung mit Verweisung", "Vertagung - nachträglich für Gremium erledigt",
    "Vertagung mit Anhörung", "Vertagung nach 20 Uhr", "zurückgestellt", "Sitzung ausgefallen",
    "nicht beschlussfähig - erneute Beratung", "erneute Beratung", "erneute Beratung wegen Formfehler", "Wiedervorlage",
]
_SONSTIG = [
    "zur Kenntnis genommen", "erledigt", "Ersetzung", "1. Lesung abgeschlossen", "punktweise Abstimmung", "Verweisung",
    "zurückgezogen", "punktweise Abstimmung mit Ergänzung", "punktweise Abstimmung mit Änderung", "Keine Zuständigkeit",
    "Ersetzung - punktweise Abstimmung", "Beschlussempfehlung", "Verweisung und erneute Beratung",
    "zur Kenntnis genommen mit Stellungnahme", "Nichtbefassung", "punktweise Abstimmung mit Ersetzung", "ausgereicht",
    "Benennungsverfahren - Einigung konnte nicht erzielt werden", "nachträglich für Gremium erledigt",
    "Teilbeschlussfassung mit Vertagung", "Hebung", "1. Lesung abgeschlossen sowie Verweisung", "satzweise Abstimmung",
    "erldedigt - siehe -01 Vorlage", "Überarbeitung", "siehe vorherige Beratung", "punktweise Abstimmung mit Hebung",
    "Teilbeschlussfassung mit Verweisung", "Anhörung",
]
ERGEBNIS_KLASSE: dict[str, str] = {
    **{w: "beschlossen" for w in _BESCHLOSSEN},
    **{w: "abgelehnt" for w in _ABGELEHNT},
    **{w: "vertagt" for w in _VERTAGT},
    **{w: "sonstig" for w in _SONSTIG},
}


def klasse(ergebnis: str | None) -> str | None:
    if ergebnis is None or not ergebnis.strip():
        return None
    return ERGEBNIS_KLASSE.get(ergebnis.strip(), "unbekannt")


def je_vorlage(datum: str | None, beratungen: list[dict]) -> dict:
    datum = (datum or "").strip()
    gremien = {b.get("gremium_id") for b in beratungen if b.get("gremium_id")}
    klassen = [(b.get("beginn") or "", klasse(b.get("ergebnis"))) for b in beratungen]
    vertagungen = sum(1 for _, k in klassen if k == "vertagt")
    final = sorted((beginn, k) for beginn, k in klassen if beginn and k not in (None, "vertagt"))
    # Gabriel, 06.12.2026: Sitzung vor dem Vorlagendatum = Datum unplausibel, keine Durchlaufzeit.
    nach_sitzung = bool(datum) and any(beginn and beginn[:10] < datum[:10] for beginn, _ in klassen)
    basis = {"anzahl_gremien": len(gremien), "vertagungen": vertagungen, "datum_nach_sitzung": nach_sitzung}
    if not final:
        return {"durchlaufzeit_tage": None, **basis, "ergebnis": "offen"}
    beginn = final[-1][0]
    # Gabriel, 08.12.2026: gleicher Beginn mit verschiedenen Klassen = Richtung unklar, nicht der Klassenname
    am_ende = {kl for b, kl in final if b == beginn}
    k = am_ende.pop() if len(am_ende) == 1 else "sonstig"
    # Gabriel, 07.12.2026: ohne Vorlagendatum keine Durchlaufzeit, die Entscheidung zaehlt trotzdem.
    tage = None if nach_sitzung or not datum else (date.fromisoformat(beginn[:10]) - date.fromisoformat(datum[:10])).days
    return {"durchlaufzeit_tage": tage, **basis, "ergebnis": k}
