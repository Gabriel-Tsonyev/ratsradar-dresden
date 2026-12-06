"""Label-Werkzeug fuer labels/stichprobe.csv im Terminal. Speichert nach jeder Vorlage.

Aufruf (im Repository-Ordner):  .venv\\Scripts\\python -X utf8 -m ratsradar.labeln [labels\\handprobe.csv]
Zeigt nur Titel, Vorlagentyp und den Text, den auch das Modell bekommt. Nie eine Modellausgabe.
"""
import csv
import hashlib
import os
import textwrap
from pathlib import Path

from . import config, pdftext

PFAD = config.LABELS / "stichprobe.csv"
SEITE = 2500


def lies(pfad: Path) -> list[dict]:
    with open(pfad, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def speichere(zeilen: list[dict], pfad: Path) -> None:
    tmp = pfad.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(zeilen[0]))
        w.writeheader()
        w.writerows(zeilen)
    os.replace(tmp, pfad)


def offene(zeilen: list[dict]) -> list[dict]:
    return [z for z in zeilen if not z["label_mobilitaet"].strip()]


def reihenfolge(ids: list[str]) -> list[str]:
    """Feste, gemischte Reihenfolge, damit Kandidaten und Zufall nicht als Block kommen."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{config.STARTWERT}:{i}".encode()).hexdigest())


def werte_eingabe(eingabe: str) -> tuple[str, str] | None:
    e = eingabe.replace(" ", "")
    if e == "0":
        return "0", "keines"
    if len(e) == 2 and e[0] == "1" and e[1].isdigit() and 1 <= int(e[1]) <= len(config.UNTERTHEMEN):
        return "1", config.UNTERTHEMEN[int(e[1]) - 1]
    return None


def setze(zeilen: list[dict], oparl_id: str, mob: str, unterthema: str) -> None:
    for z in zeilen:
        if z["oparl_id"] == oparl_id:
            z["label_mobilitaet"], z["label_unterthema"] = mob, unterthema


def _zeige(z: dict, text: str | None, ab: int, rest: int) -> None:
    print("\n" + "=" * 78)
    print(f"Noch offen: {rest}   |   Vorlagentyp: {z['vorlagentyp']}")
    print("Titel: " + z["titel"])
    if not text:
        print("Volltext: keiner. Entscheide nur aus Titel und Vorlagentyp (im Zweifel 0).")
    else:
        stueck = text[ab:ab + SEITE]
        print(f"Volltext, Zeichen {ab} bis {ab + len(stueck)} von {min(len(text), config.MAX_ZEICHEN)}:")
        print(textwrap.fill(stueck, 78))
    print("-" * 78)
    print("0 = keine Mobilitaet   |   1 und Nummer = Mobilitaet mit Unterthema:")
    print("   " + "   ".join(f"{i}={u}" for i, u in enumerate(config.UNTERTHEMEN, 1)))
    print("m = mehr Text   u = letzte Eingabe zuruecknehmen   q = beenden (gespeichert ist schon)")


def pfad_aus(argumente: list[str]) -> Path:
    """Label-Datei aus dem ersten Argument (z. B. labels/handprobe.csv), sonst labels/stichprobe.csv."""
    return Path(argumente[0]) if argumente else PFAD


def main() -> None:
    import sys
    pfad = pfad_aus(sys.argv[1:])
    zeilen = lies(pfad)
    letzte = []
    while True:
        offen = {z["oparl_id"]: z for z in offene(zeilen)}
        if not offen:
            print(f"Alle {len(zeilen)} gelabelt. Datei:", pfad)
            return
        z = offen[reihenfolge(list(offen))[0]]
        text = None
        if z["pdf_pfad"] and z["ohne_volltext"] != "1":
            text, _ = pdftext.text(Path(z["pdf_pfad"]))
            text = text[: config.MAX_ZEICHEN] if text else None
        ab = 0
        while True:
            _zeige(z, text, ab, len(offen))
            e = input("> ").strip().lower()
            if e == "q":
                return
            if e == "m":
                ab = ab + SEITE if text and ab + SEITE < len(text) else 0
                continue
            if e == "u":
                if letzte:
                    setze(zeilen, letzte.pop(), "", "")
                    speichere(zeilen, pfad)
                    print("Zurueckgenommen.")
                break
            w = werte_eingabe(e)
            if w is None:
                print("Ungueltig. Beispiele: 0   oder   1 3")
                continue
            setze(zeilen, z["oparl_id"], *w)
            speichere(zeilen, pfad)
            letzte.append(z["oparl_id"])
            break


if __name__ == "__main__":
    main()
