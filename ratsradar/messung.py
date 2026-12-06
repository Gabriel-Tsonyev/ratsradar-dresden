"""Guete der Themenklasse am zurueckgehaltenen Test-Satz: Precision, Recall, Wilson-Intervall, Vergleich mit Titel-Muster."""
import csv
import json
import math
import time
from pathlib import Path

from . import config
from .muster import TITEL_MUSTER, ist_kandidat

JA = {"1", "ja", "true", "j", "x"}
NEIN = {"0", "nein", "false", "n"}


def guete(labels: list[bool], vorhersagen: list[bool]) -> dict:
    tp = sum(l and v for l, v in zip(labels, vorhersagen))
    fp = sum(v and not l for l, v in zip(labels, vorhersagen))
    fn = sum(l and not v for l, v in zip(labels, vorhersagen))
    tn = sum(not l and not v for l, v in zip(labels, vorhersagen))
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "n": len(labels),
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n == 0:
        return None
    p = k / n
    nenner = 1 + z * z / n
    mitte = (p + z * z / (2 * n)) / nenner
    breite = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / nenner
    return (mitte - breite, mitte + breite)


def _erreicht(g: dict) -> bool:
    return all(g.get(k) is not None and g[k] >= config.SCHWELLE for k in ("precision", "recall"))


def befund_umfang(m: dict) -> str:
    if _erreicht(m["gesamt"]):
        return "gesamt"
    if _erreicht(m["mit_volltext"]):
        return "nur_mit_volltext"
    return "keiner"


def _mit_intervallen(g: dict) -> dict:
    return {**g,
            "precision_95": wilson(g["tp"], g["tp"] + g["fp"]),
            "recall_95": wilson(g["tp"], g["tp"] + g["fn"])}


def _label(wert: str, vid: str) -> bool:
    w = (wert or "").strip().lower()
    if w in JA:
        return True
    if w in NEIN:
        return False
    raise ValueError(f"Label fehlt oder unlesbar bei {vid}: {wert!r}")


def lies_labels(labelpfad: Path, satz: str) -> list[dict]:
    with open(labelpfad, encoding="utf-8-sig", newline="") as f:
        zeilen = [z for z in csv.DictReader(f) if z["satz"] == satz]
    for z in zeilen:
        z["label"] = _label(z["label_mobilitaet"], z["oparl_id"])
    return zeilen


def auswerten(con, zeilen: list[dict], prompt_fassung: str) -> dict:
    """Guete fuer die uebergebenen gelabelten Zeilen; Modellfehler zaehlen gegen das Modell."""
    faelle = []
    for z in zeilen:
        r = con.execute("select mobilitaet, ohne_volltext, fehler, prompt_fassung from klasse where vorlage_id = ?",
                        (z["oparl_id"],)).fetchone()
        if r is None or r[3] != prompt_fassung:
            raise ValueError(f"keine Vorhersage mit Fassung {prompt_fassung} fuer {z['oparl_id']}")
        mob, ohne, fehler, _ = r
        # Fehler: nie stilles Nein. Gewertet als falsche Vorhersage (Gegenteil des Labels).
        vorhersage = (not z["label"]) if fehler else bool(mob)
        faelle.append({"id": z["oparl_id"], "label": z["label"], "modell": vorhersage, "fehler": bool(fehler),
                       "ohne": bool(ohne), "schicht": z["schicht"], "muster": ist_kandidat(z["titel"])})

    def g(teil, quelle):
        return _mit_intervallen(guete([f["label"] for f in teil], [f[quelle] for f in teil]))

    def drei(quelle, teil=faelle):
        return {"gesamt": g(teil, quelle),
                "mit_volltext": g([f for f in teil if not f["ohne"]], quelle),
                "ohne_volltext": g([f for f in teil if f["ohne"]], quelle)}

    modell = drei("modell")
    return {
        "modell": modell,
        "titel_muster": drei("muster"),
        "je_schicht": {s: {"modell": g([f for f in faelle if f["schicht"] == s], "modell"),
                           "titel_muster": g([f for f in faelle if f["schicht"] == s], "muster")}
                       for s in ("kandidat", "zufall")},
        "befund_umfang": befund_umfang(modell),
        "fallzahl": len(faelle),
        "positive_labels": sum(f["label"] for f in faelle),
        "modell_fehler": sum(f["fehler"] for f in faelle),
        "fehlfaelle": [f["id"] for f in faelle if f["label"] != f["modell"]],
    }


def _sperre(con, stand: str) -> None:
    con.execute("insert or ignore into messsperre values ('test', ?)", (stand,))
    con.commit()


def sperre_nachtragen(con, zielpfad: Path) -> bool:
    """Messung aus der Zeit vor der Datenbank-Sperre: Sperre nachtragen, damit Loeschen der Datei nicht hilft."""
    if not zielpfad.exists():
        return False
    try:
        stand = json.loads(zielpfad.read_text(encoding="utf-8")).get("stand") or "unbekannt"
    except (ValueError, AttributeError):
        stand = "unbekannt"
    _sperre(con, stand)
    return True


def messe_test(con, labelpfad: Path, zielpfad: Path, *, prompt_fassung: str | None = None) -> dict:
    gesperrt = con.execute("select stand from messsperre where satz = 'test'").fetchone()
    if gesperrt:
        raise FileExistsError(f"Test-Satz bereits gemessen (Stand {gesperrt[0]}): der Test-Satz wird genau einmal gemessen")
    if sperre_nachtragen(con, zielpfad):
        raise FileExistsError(f"{zielpfad} existiert: der Test-Satz wird genau einmal gemessen")
    if prompt_fassung is None:
        from .klassifikation import PROMPT_FASSUNG
        prompt_fassung = PROMPT_FASSUNG
    a = auswerten(con, lies_labels(labelpfad, "test"), prompt_fassung)
    ergebnis = {
        "stand": time.strftime("%Y-%m-%d"),
        "modell_name": config.MODELL,
        "prompt_fassung": prompt_fassung,
        "schwelle": config.SCHWELLE,
        "label_quelle": config.LABEL_QUELLE,
        "titel_muster_staemme": list(TITEL_MUSTER),
        "fallzahl_test": a.pop("fallzahl"),
        **a,
    }
    zielpfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = zielpfad.with_suffix(".part")  # kein halb geschriebenes messung.json, das den Satz sperrt
    tmp.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(zielpfad)
    _sperre(con, ergebnis["stand"])
    return ergebnis


def main() -> None:
    """python -m ratsradar.messung <entwicklung|test>: entwicklung druckt nur, test schreibt export/messung.json."""
    import sys

    from . import db
    from .klassifikation import PROMPT_FASSUNG
    con = db.verbinde(config.DB_PFAD)
    sperre_nachtragen(con, config.EXPORT / "messung.json")
    if sys.argv[1:] == ["test"]:
        r = messe_test(con, config.LABEL_DATEI, config.EXPORT / "messung.json")
    else:
        r = auswerten(con, lies_labels(config.LABEL_DATEI, "entwicklung"), PROMPT_FASSUNG)
        r["prompt_fassung"] = PROMPT_FASSUNG
    kurz = {k: r[k] for k in ("prompt_fassung", "befund_umfang", "modell_fehler", "fehlfaelle")}
    kurz["modell"] = {t: {k: r["modell"][t][k] for k in ("n", "tp", "fp", "fn", "tn", "precision", "recall")}
                      for t in r["modell"]}
    kurz["titel_muster_gesamt"] = {k: r["titel_muster"]["gesamt"][k] for k in ("precision", "recall")}
    print(json.dumps(kurz, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
