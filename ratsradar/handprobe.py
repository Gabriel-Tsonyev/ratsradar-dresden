"""Handlabel-Gegenprobe an 20 Vorlagen des Test-Satzes (Gabriel, 06.12.2026).

Ersetzt die Referenz von Opus 5.5 nicht, sondern prueft sie an einer kleinen Stichprobe gegen menschliches Urteil.

Aufruf:
  python -m ratsradar.handprobe ziehen      -> labels/handprobe.csv (ohne Labels, ohne Modellausgabe)
  python -X utf8 -m ratsradar.labeln labels/handprobe.csv   (Gabriel labelt)
  python -m ratsradar.handprobe auswerten   -> Feld "handprobe" in export/messung.json
"""
import json
import random
import sys
from pathlib import Path

from . import config
from .messung import lies_labels
from .stichprobe import SPALTEN, schreibe_labeldatei

JE_SCHICHT = 10
PFAD = config.LABELS / "handprobe.csv"
QUELLE = config.LABELS / "stichprobe.csv"


def waehle(zeilen: list[dict], *, startwert: int = config.STARTWERT) -> list[dict]:
    test = sorted((z for z in zeilen if z["satz"] == "test"), key=lambda z: z["oparl_id"])
    zufall = random.Random(startwert)
    auswahl = []
    for schicht in ("kandidat", "zufall"):
        for z in zufall.sample([z for z in test if z["schicht"] == schicht], JE_SCHICHT):
            auswahl.append({**{k: z[k] for k in SPALTEN}, "label_mobilitaet": "", "label_unterthema": ""})
    return auswahl


def pruefe_handprobe(hand: list[dict], gezogen: list[dict], referenz: dict[str, bool]) -> None:
    """Gelabelte Datei muss genau die gezogenen 20 Vorlagen tragen, jede einmal, jede mit Referenz."""
    ids = [z["oparl_id"] for z in hand]
    soll = 2 * JE_SCHICHT
    if len(ids) != soll:
        raise ValueError(f"Handprobe hat {len(ids)} Zeilen, erwartet {soll}")
    if len(set(ids)) != len(ids):
        raise ValueError("Handprobe enthaelt eine Vorlage doppelt")
    fremd = set(ids) - {z["oparl_id"] for z in gezogen}
    if fremd:
        raise ValueError(f"Handprobe enthaelt {len(fremd)} nicht gezogene Vorlagen")
    ohne = set(ids) - set(referenz)
    if ohne:
        raise ValueError(f"{len(ohne)} Vorlagen der Handprobe ohne Referenz-Label")


def vergleiche(con, hand: list[dict], referenz: dict[str, bool], prompt_fassung: str) -> dict:
    """Zaehlwerte Hand gegen Referenz und Hand gegen Modell. Modellfehler zaehlen als Abweichung."""
    ab_ref, ab_mod = [], []
    for z in hand:
        r = con.execute("select mobilitaet, fehler, prompt_fassung from klasse where vorlage_id = ?",
                        (z["oparl_id"],)).fetchone()
        if r is None or r[2] != prompt_fassung:
            raise ValueError(f"keine Vorhersage mit Fassung {prompt_fassung} fuer {z['oparl_id']}")
        if referenz[z["oparl_id"]] != z["label"]:
            ab_ref.append(z["oparl_id"])
        if r[1] or bool(r[0]) != z["label"]:
            ab_mod.append(z["oparl_id"])
    n = len(hand)
    return {"n": n, "hand_gleich_referenz": n - len(ab_ref), "hand_gleich_modell": n - len(ab_mod),
            "abweichungen_referenz": sorted(ab_ref), "abweichungen_modell": sorted(ab_mod)}


def schreibe_in_messung(pfad: Path, handprobe: dict) -> None:
    m = json.loads(pfad.read_text(encoding="utf-8"))
    m["handprobe"] = handprobe
    pfad.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    if sys.argv[1:] == ["ziehen"]:
        from .labeln import lies
        schreibe_labeldatei(waehle(lies(QUELLE)), PFAD)
        print("Handprobe: 20 Vorlagen in", PFAD)
    elif sys.argv[1:] == ["auswerten"]:
        from . import db
        from .klassifikation import PROMPT_FASSUNG
        from .labeln import lies
        hand = lies_labels(PFAD, "test")
        referenz = {z["oparl_id"]: z["label"] for z in lies_labels(config.LABEL_DATEI, "test")}
        pruefe_handprobe(hand, waehle(lies(QUELLE)), referenz)
        v = vergleiche(db.verbinde(config.DB_PFAD), hand, referenz, PROMPT_FASSUNG)
        v["label_quelle"] = "Mensch (Projektautor), blind, nach codebuch.md"
        schreibe_in_messung(config.EXPORT / "messung.json", v)
        print(json.dumps(v, ensure_ascii=False, indent=1))
    else:
        raise SystemExit("Aufruf: python -m ratsradar.handprobe ziehen|auswerten")


if __name__ == "__main__":
    main()
